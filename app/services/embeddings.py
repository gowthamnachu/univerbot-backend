from typing import List
import httpx

from app.config import settings
from app.db import supabase_admin


async def generate_embeddings(text: str) -> List[float]:
    """Generate embeddings using the microservice."""
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{settings.embedding_service_url}/embed",
                json={"text": text}
            )
            response.raise_for_status()
            data = response.json()
            return data["embedding"]
    except Exception as e:
        print(f"Error generating embeddings: {e}")
        raise


async def generate_query_embedding(text: str) -> List[float]:
    """Generate embeddings for a query."""
    return await generate_embeddings(text)


async def store_embeddings(chunk_id: str, embedding: List[float]) -> None:
    """Store embeddings in the database."""
    try:
        print(f"📝 Storing embedding for chunk {chunk_id}, dimension: {len(embedding)}")
        
        # Convert to string format for Supabase (it expects string representation)
        embedding_str = str(embedding)
        
        response = supabase_admin.table("document_chunks").update({
            "embedding": embedding_str
        }).eq("id", chunk_id).execute()
        
        print(f"✅ Embedding stored successfully for chunk {chunk_id}")
        print(f"   Response: {response.data if response.data else 'No data returned'}")
    except Exception as e:
        print(f"❌ Error storing embeddings for chunk {chunk_id}: {e}")
        raise
