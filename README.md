# UniverBot Backend

FastAPI backend for the UniverBot AI Chatbot Builder platform.

## Getting Started

```bash
# Create virtual environment
python -m venv venv

# Activate virtual environment
source venv/bin/activate  # Linux/Mac
venv\Scripts\activate     # Windows

# Install dependencies
pip install -r requirements.txt

# Run development server
uvicorn app.main:app --reload
```

API will be available at [http://localhost:8000](http://localhost:8000).

## API Documentation

Once running, visit:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## Features

- Bot CRUD operations
- Document upload and processing
- PDF/TXT/MD text extraction
- Text chunking with overlap
- Gemini embeddings generation
- Vector similarity search (RAG)
- Chat with context retrieval
- API key authentication
- Groq LLaMA3 fallback

## Project Structure

```
app/
├── api/           # API routes
├── core/          # Auth & middleware
├── db/            # Database clients
├── models/        # Pydantic schemas
├── services/      # Business logic
├── config.py      # Settings
└── main.py        # FastAPI app
```
