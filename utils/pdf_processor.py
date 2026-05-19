from pypdf import PdfReader
import io

def extract_text_from_pdf(file_bytes):
    # Read the bytes into a PDF reader
    reader = PdfReader(io.BytesIO(file_bytes))
    text = ""
    for page in reader.pages:
        text += page.extract_text() + "\n"
    return text