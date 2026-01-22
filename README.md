# Backend API - UniverBot

Production-ready FastAPI backend for UniverBot chatbot builder platform.

## Features

- 🤖 **Multi-Provider LLM**: Cerebras (primary), Gemini, Groq fallback cascade
- 🧠 **RAG System**: Intelligent retrieval with hybrid keyword+vector search
- 📚 **Knowledge Base**: PDF upload, web scraping (Crawl4AI), chunking
- 🔍 **Query Processing**: Preprocessing, type detection, context enhancement
- 🔐 **Authentication**: Supabase Auth with JWT
- 📊 **Database**: Supabase PostgreSQL with pgvector
- 🌐 **Web Scraping**: Crawl4AI with Playwright for dynamic content
- 🎯 **Production-Ready**: Comprehensive error handling, input validation, security

## Quick Start

### Local Development

1. **Install Dependencies**

   ```bash
   cd backend
   python -m venv backendvenv
   backendvenv\Scripts\activate  # Windows
   # source backendvenv/bin/activate  # Mac/Linux

   pip install -r requirements.txt
   ```

2. **Install Playwright Browsers**

   ```bash
   playwright install
   ```

3. **Configure Environment Variables**

   ```bash
   cp .env.example .env
   # Edit .env with your actual values
   ```

4. **Run Development Server**

   ```bash
   uvicorn app.main:app --reload --port 8000
   ```

5. **Access API**
   - API: http://localhost:8000
   - Docs: http://localhost:8000/docs
   - Health: http://localhost:8000/health

## Deployment

### Koyeb Deployment (Recommended)

See [DEPLOYMENT.md](DEPLOYMENT.md) for complete deployment guide.

**Quick Steps:**

1. Push to GitHub
2. Connect to Koyeb
3. Configure environment variables
4. Deploy

**Deployment Files:**

- `Procfile` - Process command
- `runtime.txt` - Python version
- `koyeb.yaml` - Koyeb configuration
- `requirements.txt` - Dependencies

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
