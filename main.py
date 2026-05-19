from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from services.redactor import PiiRedactor
from services.vector_store import VectorStoreManager
from fastapi import UploadFile, File, Form 
import os
from google import genai  
from dotenv import load_dotenv
from utils.parse_spaced_text import fix_spaced_text
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

# Define a retry strategy for 429 errors
@retry(
    stop=stop_after_attempt(5), 
    wait=wait_exponential(multiplier=1, min=4, max=20),
    retry=retry_if_exception_type(Exception) # You can refine this to specifically catch Google API errors
)
def safe_generate_content(prompt):
    # This will wait and try again if Gemini says "Resource Exhausted"
    return client.models.generate_content(
        model="gemini-2.0-flash",
        contents=prompt
    )


load_dotenv()

# Initialize the new Client
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

app = FastAPI(title="Secure AI Sanitizer")
redactor = PiiRedactor()
vdb = VectorStoreManager()

class SanitizeRequest(BaseModel):
    query: str
    tenant_id: str

@app.post("/ingest")
async def ingest_data(request: SanitizeRequest):
    try:
        # 1. Sanitize
        clean_text = redactor.redact_text(request.query)
        print(clean_text)
        
        # 2. Store with Metadata Filtering
        doc_id = vdb.add_document(
            text=clean_text, 
            tenant_id=request.tenant_id,
            metadata={"source": "manual_upload"}
        )
        
        return {
            "status": "success",
            "document_id": doc_id,
            "sanitized_preview": clean_text[:50] + "...",
            "tenant_id": request.tenant_id
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/search")
async def search_data(query: str, tenant_id: str):
    try:
        raw_results = vdb.search(query, tenant_id)
        
        # CS Logic: Set a threshold. 
        # In all-MiniLM-L6-v2, a distance > 1.0 is usually a poor match.
        threshold = 0.8
        
        filtered_docs = []
        if raw_results["documents"]:
            # Zip the docs and distances to check quality
            for doc, dist in zip(raw_results["documents"][0], raw_results["distances"][0]):
                if dist < threshold:
                    filtered_docs.append(doc)
        
        return {
            "query": query,
            "tenant_id": tenant_id,
            "results": [fix_spaced_text(doc) for doc in filtered_docs],
            "distances": raw_results["distances"][0], # Return all distances for reference
            "match_count": len(filtered_docs)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
@app.post("/upload-pdf")
async def upload_pdf(
    tenant_id: str = Form(...), 
    session_id: str = Form(...),
    file: UploadFile = File(...)
):
    try:
        file_bytes = await file.read()
        
        from utils.pdf_processor import extract_text_from_pdf
        raw_text = extract_text_from_pdf(file_bytes)
        
        # 1. Clean and Fix Spacing BEFORE ingestion
        # This ensures the Vector DB has readable text
        fixed_text = fix_spaced_text(raw_text)
        clean_text = redactor.redact_text(fixed_text, session_id=session_id)
        
        # DEBUG: Print the first 500 characters of the redacted text
        print(f"--- DEBUG: REDACTED TEXT START ---")
        # print(clean_text[:500]) 
        print(f"--- DEBUG: REDACTED TEXT END ---")
        
        # 2. Ingest to Vector DB
        # Make sure your vdb.add_document handles chunking!
        doc_id = vdb.add_document(
            text=clean_text,
            tenant_id=tenant_id,
            metadata={"filename": file.filename} # Store filename in metadata
        )
        
        return {
            "filename": file.filename,
            "status": "ingested",
            "document_id": doc_id,
            "tenant_id": tenant_id
        }
    except Exception as e:
        print(e)
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/ask") 
async def ask_question(request: SanitizeRequest):
    print("Received question:", request)
    try:
        query = request.query
        tenant_id = request.tenant_id

        # 1. Retrieve data from Vector Store
        search_data = vdb.search(query, tenant_id)
        
        if not search_data or not search_data.get("documents") or not search_data["documents"][0]:
            return {"answer": "I don't have any documents in my knowledge base for your organization yet.", "sources": []}

        relevant_chunks = []
        sources = []
        
        docs = search_data["documents"][0]
        dists = search_data["distances"][0]
        metas = search_data["metadatas"][0]

        # 2. Loop through results and log distances for debugging
        print(f"--- Search Results for Tenant: {tenant_id} ---")
        for i in range(len(docs)):
            print(f"Distance: {dists[i]} | Source: {metas[i].get('filename')}")
            
            # Use a slightly more relaxed threshold (1.2) for technical terms
            if dists[i] < 1.2: 
                chunk_content = docs[i]
                relevant_chunks.append(f"Source [{metas[i].get('filename')}]: {chunk_content}")
                sources.append(metas[i].get("filename", "Unknown"))

        if not relevant_chunks:
            return {"answer": "I found your documents, but they don't seem to contain information relevant to that specific question.", "sources": []}

        context = "\n\n".join(relevant_chunks)
        

        # 3. Enhanced Prompt for Gemini
        prompt = f"""
                You are a professional assistant for the organization '{tenant_id}'.

                Your goal is to answer the user's question accurately using the provided context. 
                - If the context contains the answer (even partially), provide a clear and concise response.
                - Only if the information is truly missing from the context should you say it is not available.
                - Mention the source document name if possible.

                CONTEXT:
                {context}

                QUESTION:
                {query}
                
                """
                
        print(f"DEBUG - FINAL PROMPT SENT TO GEMINI:\n{prompt}")

        response = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=prompt
        )
        
        return {
            "answer": response.text.strip(),
            "sources": list(set(sources))
        }

    except Exception as e:
        if "429" in str(e):
            return {"answer": "The AI is currently busy. Please wait a moment and try again.", "sources": []}
        return {"answer": f"Error: {str(e)}", "sources": []}
    
@app.delete("/delete-document/{vector_id}")
async def delete_document(vector_id: str, tenant_id: str):
    try:
        # chroma_client.get_collection(name=f"tenant_{tenant_id}")
        collection = vdb.get_collection(tenant_id)
        collection.delete(ids=[vector_id])
        return {"status": "deleted", "vector_id": vector_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="localhost", port=8000)