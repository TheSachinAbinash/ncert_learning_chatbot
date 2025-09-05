import requests
import json
import os
from PyPDF2 import PdfReader

# This script requires the 'requests' and 'PyPDF2' libraries.
# Install them using: pip install requests PyPDF2
#
# It also requires Ollama to be running on your machine.
# Make sure you have pulled a model, e.g., `ollama pull llama3`
#
# INSTRUCTIONS:
# 1. Download the NCERT PDF textbooks and place them in the same folder as this script.
# 2. Name them according to the `TEXTBOOK_FILES` dictionary below.

# --- File Configuration ---
TEXTBOOK_FILES = {
    "Physics": ["leph1an_merged.pdf", "leph2ps_merged.pdf"],
    "Chemistry": ["lech1ps-merged.pdf", "lech2ps-merged.pdf"],
    "Biology": ["lebo1ps-combined.pdf"],
}

OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "llama3.1:8b" # Change this if you are using a different model

def read_pdf_text(file_path):
    """
    Extracts text from a given PDF file.
    """
    if not os.path.exists(file_path):
        print(f"\n[ERROR] File not found: {file_path}")
        print("Please make sure you have downloaded the required NCERT textbook PDFs and placed them in the same directory as this script.")
        return None
    
    print(f"[INFO] Reading {file_path}...")
    text = ""
    try:
        with open(file_path, "rb") as f:
            reader = PdfReader(f)
            for page in reader.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
        return text
    except Exception as e:
        print(f"\n[ERROR] Could not read PDF file {file_path}. Error: {e}")
        return None

def load_textbook_data():
    """
    Loads textbook content from the configured PDF files.
    """
    textbook_data = {}
    for subject, files in TEXTBOOK_FILES.items():
        content = ""
        for file in files:
            file_content = read_pdf_text(file)
            if file_content:
                content += file_content
        if content:
            textbook_data[subject] = content
    return textbook_data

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
        response = requests.post(OLLAMA_URL, json=payload, timeout=120) # Added timeout
        response.raise_for_status()  # Raise an exception for bad status codes (4xx or 5xx)
        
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
    print("--- NCERT AI Learning Agent (Terminal) ---")
    print("Loading textbook data from local PDFs...")
    
    TEXTBOOK_DATA = load_textbook_data()
    if not TEXTBOOK_DATA:
        print("\nCould not load any textbook data. Exiting.")
        return

    print("\nTextbook data loaded successfully.")
    print("Type 'exit' or 'quit' at any time to leave.")

    while True:
        # 1. Get Subject
        print("\nSelect a subject:")
        subjects = list(TEXTBOOK_DATA.keys())
        for i, subject in enumerate(subjects, 1):
            print(f"  {i}. {subject}")
        
        subject_choice = input("> ").lower().strip()
        if subject_choice in ['exit', 'quit']: break
        
        try:
            subject = subjects[int(subject_choice) - 1]
        except (ValueError, IndexError):
            print("Invalid selection. Please try again.")
            continue
            
        # 2. Get Action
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

        # 3. Get User Query
        query_prompt = "Enter the topic to summarize/quiz:" if action in ["summarize", "quiz"] else "Enter your question:"
        print(f"\n{query_prompt}")
        user_query = input("> ").strip()
        if user_query.lower() in ['exit', 'quit']: break
        if not user_query:
            print("Input cannot be empty.")
            continue
            
        # 4. Construct Prompt and Call LLM
        context = TEXTBOOK_DATA[subject]
        system_instruction = ""
        prompt = ""

        # System instructions remain the same
        if action == 'summarize':
            system_instruction = "You are an expert NCERT tutor. Your task is to provide a clear and concise summary of a given topic based ONLY on the provided textbook chapter context. Do not use any external knowledge. Structure the output with a main heading for the topic and use bullet points for key concepts."
            prompt = f"Based on the provided chapter context on \"{subject}\", please summarize the topic: \"{user_query}\"."
        elif action == 'quiz':
            system_instruction = "You are an expert NCERT quiz creator. Your task is to generate a 5-question multiple-choice quiz on a given topic based ONLY on the provided textbook chapter context. Each question must have four options (A, B, C, D), with only one correct answer. Do not use any external knowledge. After the questions, provide a clearly labeled \"Answer Key\"."
            prompt = f"Based on the provided chapter context on \"{subject}\", please generate a 5-question MCQ test on the topic: \"{user_query}\"."
        else: # ask
            system_instruction = "You are an expert NCERT tutor. Your task is to answer a specific question based ONLY on the provided textbook chapter context. Answer clearly and directly. If the information to answer the question is not available in the provided text, you must state: \"The information to answer this question is not available in the provided context.\" Do not use any external knowledge."
            prompt = f"Based on the provided chapter context on \"{subject}\", please answer the following question: \"{user_query}\"."
        
        # The context is now much larger, so we need a very clear prompt structure.
        full_prompt = f"{system_instruction}\n\n### FULL TEXTBOOK CONTEXT START ###\n{context}\n### FULL TEXTBOOK CONTEXT END ###\n\nBased on the context provided above, perform the following request:\n{prompt}"
        
        print("\n🤖 Generating response... (This may take a moment with the full textbook context)")
        response = call_ollama(full_prompt, OLLAMA_MODEL)
        
        print("\n--- Generated Output ---")
        print(response)
        print("------------------------")


if __name__ == "__main__":
    main()

