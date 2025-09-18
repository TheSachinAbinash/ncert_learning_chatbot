import fitz
import re
import tiktoken
import chromadb
import os
import yaml
from tqdm import tqdm
from langchain_community.embeddings import OllamaEmbeddings

# --- Constants ---
OLLAMA_EMBEDDING_MODEL = "nomic-embed-text"
CONFIG_PATH = "config.yaml"


def load_config(config_path=CONFIG_PATH):
    """Loads the configuration from a YAML file."""
    try:
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
        print(f"Successfully loaded configuration from {config_path}")
        return config
    except FileNotFoundError:
        print(f"Error: Configuration file not found at {config_path}")
        raise
    except yaml.YAMLError as e:
        print(f"Error parsing YAML file: {e}")
        raise

def parse_pdf_hierarchically(pdf_path, start_page, end_page):
    """Extracts text from a PDF, attempting to identify structural sections."""
    sections = []
    title_pattern = re.compile(r'^\s*(?:unit|chapter)\s+([0-9IVX]+)\s*\n(.*?)\n', re.IGNORECASE | re.MULTILINE)
    section_pattern = re.compile(r'^\s*(\d+\.\d+)\s+([^\n]+)', re.IGNORECASE | re.MULTILINE)
    current_metadata = { "source_file": os.path.basename(pdf_path), "title_num": "0", "title_name": "Preface", "section_num": "0.0", "section_name": "Introduction" }
    current_text = ""
    with fitz.open(pdf_path) as doc:
        for page_num in range(start_page - 1, min(end_page, len(doc))):
            page_text = doc.load_page(page_num).get_text("text")
            title_match = title_pattern.search(page_text)
            section_match = section_pattern.search(page_text)
            if title_match:
                if current_text: sections.append({"text": current_text.strip(), "metadata": current_metadata.copy()})
                current_text = page_text
                current_metadata.update({
                    "title_num": title_match.group(1).strip(), "title_name": title_match.group(2).strip(),
                    "section_num": f"{title_match.group(1).strip()}.0", "section_name": "Introduction",
                    "page": page_num + 1
                })
            elif section_match:
                if current_text: sections.append({"text": current_text.strip(), "metadata": current_metadata.copy()})
                current_text = page_text
                current_metadata.update({
                    "section_num": section_match.group(1).strip(), "section_name": section_match.group(2).strip(),
                    "page": page_num + 1
                })
            else:
                current_text += "\n" + page_text
    if current_text: sections.append({"text": current_text.strip(), "metadata": current_metadata.copy()})
    return sections

def clean_scientific_text(text):
    """Cleans common artifacts from scientific PDF text."""
    text = text.lower()
    text = re.sub(r'reprint \d+-\d+', '', text)
    text = re.sub(r'\b(chemistry|physics|biology)\b', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def split_text_into_chunks(text, max_tokens, overlap_tokens):
    """Splits text into chunks based on token count."""
    encoding = tiktoken.get_encoding("cl100k_base")
    tokens = encoding.encode(text)
    chunks = []
    start = 0
    while start < len(tokens):
        end = start + max_tokens
        chunk_tokens = tokens[start:min(end, len(tokens))]
        chunks.append(encoding.decode(chunk_tokens))
        if end >= len(tokens): break
        start += max_tokens - overlap_tokens
    return chunks

def generate_embeddings_in_batches(chunks, batch_size):
    """Generates embeddings using a local Ollama model, processing in batches."""
    all_embeddings = []
    embedding_model = OllamaEmbeddings(model=OLLAMA_EMBEDDING_MODEL)
    for i in tqdm(range(0, len(chunks), batch_size), desc="Embedding Batches"):
        batch = chunks[i:i + batch_size]
        try:
            output = embedding_model.embed_documents(batch)
            all_embeddings.extend(output)
        except Exception as e:
            print(f"[ERROR] Error embedding batch {i//batch_size}: {e}")
            all_embeddings.extend([None] * len(batch))
    return all_embeddings

def store_in_chromadb(db_path, collection_name, chunks, embeddings, metadatas):
    """Stores the processed chunks, embeddings, and metadata in ChromaDB."""
    if not chunks:
        print("No valid chunks to store.")
        return
    client = chromadb.PersistentClient(path=db_path)
    collection = client.get_or_create_collection(name=collection_name)
    ids = [f"{collection_name}_{i}" for i in range(collection.count(), collection.count() + len(chunks))]
    collection.add(embeddings=embeddings, documents=chunks, metadatas=metadatas, ids=ids)
    print(f"Storage complete for {collection_name}. Total documents in collection: {collection.count()}")


def main():
    """Main orchestration function to run the processing pipeline."""
    config = load_config()
    db_path = config['db_path']
    settings = config['global_settings']

    for job in config['textbook_jobs']:
        print(f"{'='*80}Processing Job for Collection: {job['collection_name']}{'='*80}")
        
        all_parsed_sections = []
        base_path = os.path.dirname(CONFIG_PATH)
        dataset_path = os.path.join(base_path, 'dataset')

        for pdf_file in job['file_paths']:
            pdf_path = os.path.join(dataset_path, pdf_file)
            if not os.path.exists(pdf_path):
                print(f"Warning: File not found - {pdf_path}. Skipping.")
                continue
            print(f"--- Parsing file: {pdf_path} ---")
            parsed = parse_pdf_hierarchically(pdf_path, job['start_page'], job['end_page'])
            all_parsed_sections.extend(parsed)
            print(f"Found {len(parsed)} sections in this file.")

        all_chunks, all_metadatas = [], []
        for section in tqdm(all_parsed_sections, desc=f"Chunking {job['collection_name']}"):
            cleaned_text = clean_scientific_text(section["text"])
            chunks = split_text_into_chunks(
                cleaned_text, 
                max_tokens=settings['chunk_size_tokens'], 
                overlap_tokens=settings['chunk_overlap_tokens']
            )
            for chunk in chunks:
                all_chunks.append(chunk)
                all_metadatas.append(section["metadata"])

        print(f"Total chunks to embed for {job['collection_name']}: {len(all_chunks)}")
        all_embeddings = generate_embeddings_in_batches(all_chunks, settings['embedding_batch_size'])
        
        valid_chunks, valid_embeddings, valid_metadatas = [], [], []
        for i, emb in enumerate(all_embeddings):
            if emb is not None:
                valid_chunks.append(all_chunks[i])
                valid_embeddings.append(emb)
                valid_metadatas.append(all_metadatas[i])

        store_in_chromadb(db_path, job['collection_name'], valid_chunks, valid_embeddings, valid_metadatas)

    print("\nAll processing jobs finished successfully!")

if __name__ == "__main__":
    main()
