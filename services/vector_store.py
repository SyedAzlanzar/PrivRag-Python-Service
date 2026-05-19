import chromadb
from chromadb.utils import embedding_functions
import uuid
import time
from langchain_text_splitters import RecursiveCharacterTextSplitter

class VectorStoreManager:
    def __init__(self):
        # Persistent storage
        self.client = chromadb.PersistentClient(path="./chroma_db")
        self.embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name="all-MiniLM-L6-v2"
        )
        
        # Initialize LangChain Splitter
        # 600-1000 is a 'sweet spot' for technical manuals to keep context together
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1200,
            chunk_overlap=200,
            length_function=len,
            separators=["\n\n", "\n", ".", " ", ""] # Priority list for splitting
        )

    def get_tenant_collection(self, tenant_id: str):
        # Sanitize tenant ID for ChromaDB naming rules
        safe_tenant_name = f"tenant_{tenant_id.replace('-', '_')}"
        print(f"DEBUG: Accessing Collection: {safe_tenant_name}")
        return self.client.get_or_create_collection(
            name=safe_tenant_name,
            embedding_function=self.embedding_fn
        )

    def search(self, query: str, tenant_id: str, n_results: int = 10):
        collection = self.get_tenant_collection(tenant_id)
        
        if collection.count() == 0:
            return {"documents": [[]], "distances": [[]], "metadatas": [[]]}
        
        results = collection.query(
            query_texts=[query],
            n_results=n_results,
            include=["documents", "distances", "metadatas"] 
        )
        
        # Safety normalization
        for key in ["documents", "distances", "metadatas"]:
            if results.get(key) is None:
                results[key] = [[]]
        
        return results

    def add_document(self, text: str, tenant_id: str, metadata: dict = None):
        collection = self.get_tenant_collection(tenant_id)
        
        # 1. Use LangChain for Intelligent Chunking
        # This prevents cutting technical names like "SIMATIC S7-1500" in half
        chunks = self.text_splitter.split_text(text)
        
        doc_ids = []
        filename = metadata.get("filename", "unknown_file") if metadata else "unknown_file"

        print(f"DEBUG: Ingesting {len(chunks)} chunks for {filename} (Tenant: {tenant_id})")

        for i, chunk in enumerate(chunks):
            # Unique ID for each chunk based on filename and increment
            chunk_id = f"{filename}_{str(uuid.uuid4())[:8]}_{i}"
            
            # 2. Add individual chunk to ChromaDB
            collection.add(
                documents=[chunk],
                metadatas=[metadata or {}],
                ids=[chunk_id]
            )
            doc_ids.append(chunk_id)
            
            # 3. TIER 1 BURST PROTECTION (Refined)
            # A 0.5s pause after every chunk ensures you never hit the 
            # 2000 RPM 'spike' limit during large PDF uploads.
            time.sleep(0.5) 
                
        return doc_ids[0] if doc_ids else None