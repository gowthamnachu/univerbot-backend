from typing import List
from pypdf import PdfReader
import io
import tiktoken

from app.config import settings


def count_tokens(text: str) -> int:
    """Count tokens in text using tiktoken."""
    try:
        encoding = tiktoken.get_encoding("cl100k_base")
        return len(encoding.encode(text))
    except Exception:
        # Fallback to character-based estimation
        return len(text) // 4


def chunk_text(text: str, chunk_size: int = None, chunk_overlap: int = None) -> List[str]:
    """Split text into chunks with overlap."""
    chunk_size = chunk_size or settings.chunk_size
    chunk_overlap = chunk_overlap or settings.chunk_overlap
    
    # Split by paragraphs first
    paragraphs = text.split('\n\n')
    
    chunks = []
    current_chunk = ""
    
    for paragraph in paragraphs:
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        
        # If adding this paragraph exceeds chunk size
        if count_tokens(current_chunk + "\n\n" + paragraph) > chunk_size:
            if current_chunk:
                chunks.append(current_chunk.strip())
                # Keep overlap from the end of current chunk
                words = current_chunk.split()
                overlap_words = words[-chunk_overlap:] if len(words) > chunk_overlap else words
                current_chunk = " ".join(overlap_words) + "\n\n" + paragraph
            else:
                # Single paragraph exceeds chunk size, split by sentences
                sentences = paragraph.replace('. ', '.\n').split('\n')
                for sentence in sentences:
                    sentence = sentence.strip()
                    if not sentence:
                        continue
                    if count_tokens(current_chunk + " " + sentence) > chunk_size:
                        if current_chunk:
                            chunks.append(current_chunk.strip())
                        current_chunk = sentence
                    else:
                        current_chunk = (current_chunk + " " + sentence).strip()
        else:
            current_chunk = (current_chunk + "\n\n" + paragraph).strip()
    
    # Add the last chunk
    if current_chunk:
        chunks.append(current_chunk.strip())
    
    return chunks


def extract_text_from_pdf(content: bytes) -> str:
    """Extract text from PDF bytes."""
    pdf_file = io.BytesIO(content)
    reader = PdfReader(pdf_file)
    
    text = ""
    for page in reader.pages:
        page_text = page.extract_text()
        if page_text:
            text += page_text + "\n\n"
    
    return text.strip()


def extract_text_from_txt(content: bytes) -> str:
    """Extract text from plain text file."""
    try:
        return content.decode('utf-8')
    except UnicodeDecodeError:
        return content.decode('latin-1')


async def process_document(content: bytes, filename: str, content_type: str) -> List[str]:
    """Process a document and return chunks."""
    # Extract text based on file type
    if content_type == "application/pdf":
        text = extract_text_from_pdf(content)
    elif content_type in ["text/plain", "text/markdown"]:
        text = extract_text_from_txt(content)
    else:
        raise ValueError(f"Unsupported file type: {content_type}")
    
    # Clean up text
    text = text.replace('\r\n', '\n')
    text = '\n'.join(line.strip() for line in text.split('\n'))
    
    # Chunk the text
    chunks = chunk_text(text)
    
    return chunks
