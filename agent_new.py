import requests
import json
import os
from PyPDF2 import PdfReader
from tqdm import tqdm # Import tqdm for the progress bar

# --- New Imports for RAG ---
from langchain_community.vectorstores import FAISS
from langchain_community.embeddings import OllamaEmbeddings
from langchain.text_splitter import RecursiveCharacterTextSplitter

# This script requires additional libraries.
# Install them using: pip install requests PyPDF2 langchain langchain_community faiss-cpu tqdm
#
# It also requires Ollama to be running on your machine.
#
# INSTRUCTIONS:
# 1. For best performance, pull a dedicated embedding model:
#    `ollama pull nomic-embed-text`
# 2. Download the NCERT PDF textbooks and place them in the same folder as this script.
# 3. Name them according to the `TEXTBOOK_FILES` dictionary below.
# 4. The first time you select a subject, it will create an index file (e.g., 'faiss_index_Physics').
#    You will see a progress bar during this one-time setup.

# --- File Configuration ---
TEXTBOOK_FILES = {
    "Physics": ["leph1an_merged.pdf", "leph2ps_merged.pdf"],
    "Chemistry": ["lech1ps-merged.pdf", "lech2ps-merged.pdf"],
    "Biology": ["lebo1ps-combined.pdf"],
}

OLLAMA_URL = "http://localhost:11434/api/generate"
# Model for generating the final answer (can be larger)
OLLAMA_CHAT_MODEL = "llama3.1:8b" # Change this if you are using a different model
# Model for creating embeddings (should be a dedicated, fast embedding model)
OLLAMA_EMBEDDING_MODEL = "nomic-embed-text" 

def read_pdf_text(file_path):
    """
    Extracts text from a given PDF file.
    """
    if not os.path.exists(file_path):
        print(f"\n[ERROR] File not found: {file_path}")
        print("Please make sure you have downloaded the required NCERT textbook PDFs and placed them in the same directory as this script.")
        return None
    
    text = ""
    try:
        with open(file_path, "rb") as f:
            reader = PdfReader(f)
            # Use tqdm to show progress for reading larger PDF files
            for page in tqdm(reader.pages, desc=f"Reading {os.path.basename(file_path)}"):
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
        return text
    except Exception as e:
        print(f"\n[ERROR] Could not read PDF file {file_path}. Error: {e}")
        return None

def create_or_load_vector_store(subject):
    """
    Creates a new FAISS vector store for a subject if it doesn't exist,
    or loads it from disk if it does.
    """
    index_path = f"faiss_index_{subject}"
    
    # Initialize the embedding model. For GPU usage, ensure your Ollama server is configured correctly.
    embedding_model = OllamaEmbeddings(model=OLLAMA_EMBEDDING_MODEL)

    if os.path.exists(index_path):
        print(f"[INFO] Loading existing vector store for {subject} from {index_path}...")
        return FAISS.load_local(index_path, embedding_model, allow_dangerous_deserialization=True)

    print(f"[INFO] No vector store found for {subject}. Creating a new one...")
    
    full_text = ""
    for file in TEXTBOOK_FILES[subject]:
        pdf_text = read_pdf_text(file)
        if pdf_text:
            full_text += pdf_text
    
    if not full_text:
        print(f"[ERROR] Could not read any text for {subject}.")
        return None

    print("[INFO] Splitting document into chunks...")
    text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
    chunks = text_splitter.split_text(full_text)

    print(f"[INFO] Creating {len(chunks)} embeddings for {subject}. This might take a moment...")
    try:
        # Create embeddings with a progress bar
        vector_store = FAISS.from_texts(texts=tqdm(chunks, desc="Embedding chunks"), embedding=embedding_model)
        vector_store.save_local(index_path)
        print(f"[INFO] Successfully created and saved vector store at {index_path}")
        return vector_store
    except Exception as e:
        print(f"\n[ERROR] Failed to create vector store for {subject}. Error: {e}")
        print("Please ensure your Ollama server is running and the embedding model is working correctly.")
        return None


def call_ollama(prompt, model):
    """
    Sends a prompt to the local Ollama LLM and returns the response.
    """
    try:
        payload = {
            "model": model,
            "prompt": prompt,
            "stream": False
        }
        response = requests.post(OLLAMA_URL, json=payload, timeout=180) 
        response.raise_for_status()
        
        data = response.json()
        return data.get("response", "No response content found.")

    except requests.exceptions.Timeout:
        return "Error: The request to Ollama timed out. The model might be taking too long to respond."
    except requests.exceptions.RequestException as e:
        return f"Error connecting to Ollama: {e}\nPlease make sure Ollama is running and accessible at {OLLAMA_URL}."
    except json.JSONDecodeError:
        return "Error: Could not decode the response from Ollama. It might not be valid JSON."

def main():
    """
    Main function to run the interactive terminal agent.
    """
    print("--- NCERT AI Learning Agent (Terminal with RAG) ---")
    print("Type 'exit' or 'quit' at any time to leave.")
    
    vector_stores = {} 

    while True:
        print("\nSelect a subject:")
        subjects = list(TEXTBOOK_FILES.keys())
        for i, subject in enumerate(subjects, 1):
            print(f"  {i}. {subject}")
        
        subject_choice = input("> ").lower().strip()
        if subject_choice in ['exit', 'quit']: break
        
        try:
            subject = subjects[int(subject_choice) - 1]
        except (ValueError, IndexError):
            print("Invalid selection. Please try again.")
            continue

        if subject not in vector_stores:
            vector_store = create_or_load_vector_store(subject)
            if vector_store:
                vector_stores[subject] = vector_store
            else:
                print(f"Could not initialize knowledge base for {subject}. Please check file paths and Ollama status.")
                continue
        
        retriever = vector_stores[subject].as_retriever()
            
        print("\nSelect an action:")
        actions = ["Summarize Topic", "Generate MCQ Test", "Ask a Question"]
        action_keys = ["summarize", "quiz", "ask"]
        for i, action in enumerate(actions, 1):
            print(f"  {i}. {action}")

        action_choice = input("> ").lower().strip()
        if action_choice in ['exit', 'quit']: break

        try:
            action = action_keys[int(action_choice) - 1]
        except (ValueError, IndexError):
            print("Invalid selection. Please try again.")
            continue

        query_prompt = "Enter the topic to summarize/quiz:" if action in ["summarize", "quiz"] else "Enter your question:"
        print(f"\n{query_prompt}")
        user_query = input("> ").strip()
        if user_query.lower() in ['exit', 'quit']: break
        if not user_query:
            print("Input cannot be empty.")
            continue
            
        print("\n[INFO] Searching for relevant context in the textbook...")
        retrieved_docs = retriever.invoke(user_query)
        context = "\n\n".join([doc.page_content for doc in retrieved_docs])
        
        system_instruction = ""
        prompt_template = ""

        if action == 'summarize':
            system_instruction = "You are an expert NCERT tutor. Your task is to provide a clear and concise summary of the user's topic based ONLY on the provided context from the textbook. Do not use any external knowledge."
            prompt_template = f"Based on the following context, summarize the topic: '{user_query}'.\n\n### CONTEXT ###\n{context}"
        elif action == 'quiz':
            system_instruction = "You are an expert NCERT quiz creator. Your task is to generate a 5-question multiple-choice quiz on the user's topic based ONLY on the provided context. Each question must have four options (A, B, C, D), with only one correct answer. After the questions, provide a clearly labeled 'Answer Key'."
            prompt_template = f"Based on the following context, create a 5-question MCQ test on the topic: '{user_query}'.\n\n### CONTEXT ###\n{context}"
        else: # ask
            system_instruction = "You are an expert NCERT tutor. Your task is to answer the user's question based ONLY on the provided context. If the information is not in the context, state that you cannot answer based on the provided information."
            prompt_template = f"Use the following context to answer the question.\n\n### CONTEXT ###\n{context}\n\n### QUESTION ###\n{user_query}"
        
        full_prompt = f"{system_instruction}\n\n{prompt_template}"
        
        print("\n🤖 Generating response from relevant context...")
        response = call_ollama(full_prompt, OLLAMA_CHAT_MODEL)
        
        print("\n--- Generated Output ---")
        print(response)
        print("------------------------")


if __name__ == "__main__":
    main()

