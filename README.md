# PrivaRAG Backend (Python Service)

The PrivaRAG Backend is a high-performance Python microservice that acts as the intelligence and security layer for the PrivaRAG architecture. It handles document embedding, multi-tenant vector storage, and state-of-the-art NLP data sanitization before any information is sent to the LLM.

## Key Features
* Context-Aware PII Redaction: Utilizes Microsoft Presidio combined with custom deterministic regex patterns to dynamically mask generic PII and context-specific identifiers before data is embedded.
* Strict Multi-Tenant Isolation: Manages ChromaDB collections on a per-tenant basis, ensuring absolute cryptographic and logical separation between organizations.
* Retrieval-Augmented Generation (RAG): Orchestrates the retrieval of sanitized document chunks and interfaces with the LLM to generate accurate, privacy-preserved answers.
* Synchronized Deletion Protocol: Ensures that when a document is deleted from the frontend, its corresponding vector embeddings are permanently wiped from ChromaDB.

## Tech Stack
* Framework: FastAPI (Served via Uvicorn)
* Vector Database: ChromaDB (Persistent Local Storage)
* NLP Sanitization: Microsoft Presidio
* LLM Integration: Google Gemini

## Getting Started
1. Clone the repository: `git clone <repository-url>`
2. Create a virtual environment: `python -m venv .venv` and activate it
3. Install dependencies: `pip install -r requirements.txt`
4. Create `.env` and add variables: `GEMINI_API_KEY`
5. Run the server: `uvicorn main:app --reload`

## Architecture & Core Modules
* main.py: FastAPI application and route controllers
* redactor.py: The PiiRedactor class (Presidio + Custom Regex)
* vdb.py: VectorStoreManager for ChromaDB operations
