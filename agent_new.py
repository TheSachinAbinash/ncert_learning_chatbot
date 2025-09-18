"""
This module implements the agent logic for the NCERT Learning Chatbot.

It uses a RAG (Retrieval-Augmented Generation) pipeline with Ollama and ChromaDB
to answer questions, summarize topics, and generate quizzes based on pre-processed
NCERT textbook data.
"""

import json
import os
import re
import yaml
import requests
import chromadb
from langchain_community.embeddings import OllamaEmbeddings
from langchain_community.vectorstores import Chroma

# --- Constants ---
OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_CHAT_MODEL = "llama3.1:8b"
OLLAMA_EMBEDDING_MODEL = "nomic-embed-text"
CONFIG_PATH = "config.yaml"

# --- In-memory cache for retrievers and config ---
retrievers = {}
config = None


def load_app_config():
    """Loads the application configuration from the YAML file."""
    global config
    if config is None:
        try:
            with open(CONFIG_PATH, 'r') as f:
                config = yaml.safe_load(f)
            # Simple mapping from subject to the first relevant collection found
            # Note: This is a simplification. A subject might span multiple collections.
            subject_mapping = {}
            for job in config.get('textbook_jobs', []) :
                coll_name = job['collection_name']
                if 'physics' in coll_name and 'Physics' not in subject_mapping:
                    subject_mapping['Physics'] = coll_name
                elif 'chemistry' in coll_name and 'Chemistry' not in subject_mapping:
                    subject_mapping['Chemistry'] = coll_name
                elif 'biology' in coll_name and 'Biology' not in subject_mapping:
                    subject_mapping['Biology'] = coll_name
            config['subject_mapping'] = subject_mapping
        except FileNotFoundError:
            raise RuntimeError(f"Configuration file not found at {CONFIG_PATH}")
        except yaml.YAMLError as e:
            raise RuntimeError(f"Error parsing YAML file: {e}")
    return config


def get_retriever(subject):
    """Gets a retriever for the specified subject from the ChromaDB vector store."""
    if subject in retrievers:
        return retrievers[subject]

    app_config = load_app_config()
    db_path = app_config.get('db_path')
    subject_mapping = app_config.get('subject_mapping', {})
    collection_name = subject_mapping.get(subject)

    if not db_path or not collection_name:
        raise ValueError(f"No database path or collection configured for subject: {subject}")

    print(f"[INFO] Initializing retriever for {subject} from collection '{collection_name}'...")

    embedding_model = OllamaEmbeddings(model=OLLAMA_EMBEDDING_MODEL)
    client = chromadb.PersistentClient(path=db_path)

    vector_store = Chroma(
        client=client,
        collection_name=collection_name,
        embedding_function=embedding_model,
    )

    retriever = vector_store.as_retriever()
    retrievers[subject] = retriever
    return retriever


def call_ollama(prompt, model):
    """Sends a prompt to the local Ollama LLM and returns the response."""
    try:
        payload = {"model": model, "prompt": prompt, "stream": False}
        response = requests.post(OLLAMA_URL, json=payload, timeout=180)
        response.raise_for_status()
        data = response.json()
        return data.get("response", "No response content found.")
    except requests.exceptions.Timeout:
        return "Error: The request to Ollama timed out."
    except requests.exceptions.RequestException as e:
        return f"Error connecting to Ollama: {e}"
    except json.JSONDecodeError:
        return "Error: Could not decode the response from Ollama."


def run_agent(subject, action, user_query):
    """Runs the RAG agent to get a response for a given query."""
    try:
        retriever = get_retriever(subject)
    except (ValueError, RuntimeError) as e:
        print(f"[ERROR] {e}")
        return f"Could not initialize knowledge base for {subject}. Please ensure it has been processed."

    retrieved_docs = retriever.invoke(user_query)
    context = "\n\n".join([doc.page_content for doc in retrieved_docs])

    system_instruction = ""
    prompt = ""

    if action == "summarize":
        system_instruction = (
            "You are an expert NCERT tutor. Your task is to provide a clear and "
            "concise summary of a given topic based ONLY on the provided textbook "
            "chapter context. Do not use any external knowledge. Structure the output "
            "with a main heading for the topic and use bullet points for key concepts."
        )
        prompt = f'Based on the provided chapter context on "{subject}", please summarize the topic: "{user_query}".'
    elif action == "quiz":
        system_instruction = (
            'You are an expert NCERT quiz creator. Your task is to generate a '
            '5-question multiple-choice quiz on a given topic based ONLY on the '
            'provided textbook chapter context. Each question must have four options '
            '(A, B, C, D), with only one correct answer. Do not use any external '
            'knowledge. After the questions, provide a clearly labeled "Answer Key".'
        )
        prompt = f'Based on the provided chapter context on "{subject}", please generate a 5-question MCQ test on the topic: "{user_query}".'
    else:  # ask
        system_instruction = (
            'You are an expert NCERT tutor. Your task is to answer a specific '
            'question based ONLY on the provided textbook chapter context. Answer '
            'clearly and directly. If the information to answer the question is not '
            'available in the provided text, you must state: "The information to '
            'answer this question is not available in the provided context." Do not '
            'use any external knowledge.'
        )
        prompt = f'Based on the provided chapter context on "{subject}", please answer the following question: "{user_query}".'

    full_prompt = (
        f"{system_instruction}\n\n### RELEVANT TEXTBOOK CONTEXT START ###\n"
        f"{context}\n### RELEVANT TEXTBOOK CONTEXT END ###\n\n"
        f"Based on the context provided above, perform the following request:\n{prompt}"
    )

    response = call_ollama(full_prompt, OLLAMA_CHAT_MODEL)

    if action == "quiz":
        parts = re.split(
            r"(### Answer Key|**Answer Key**)", response, flags=re.IGNORECASE
        )
        if len(parts) >= 3:
            return {"questions": parts[0], "answers": parts[1] + parts[2]}
        else:
            return {"questions": response, "answers": ""}
    else:
        return response
