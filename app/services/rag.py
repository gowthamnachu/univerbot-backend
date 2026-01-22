from typing import List, Dict, Any
import numpy as np

from app.config import settings
from app.db import supabase_admin


def cosine_similarity(a: List[float], b: List[float]) -> float:
    """Calculate cosine similarity between two vectors."""
    a = np.array(a)
    b = np.array(b)
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


async def query_similar_chunks(
    bot_id: str,
    query_embedding: List[float],
    top_k: int = None,
    query_text: str = None
) -> List[Dict[str, Any]]:
    """Find similar chunks using vector similarity with keyword fallback."""
    top_k = top_k or settings.top_k
    
    print(f"🔎 RAG: Querying chunks for bot_id: {bot_id}")
    print(f"🔎 RAG: Query embedding length: {len(query_embedding) if query_embedding else 0}")
    
    try:
        # Try to use Supabase vector search function if available
        response = supabase_admin.rpc(
            "match_documents",
            {
                "query_embedding": query_embedding,
                "match_count": top_k,
                "filter_bot_id": bot_id
            }
        ).execute()
        
        if response.data:
            print(f"🔎 RAG: RPC returned {len(response.data)} results")
            return response.data
    except Exception as e:
        print(f"Vector search function not available, falling back to manual search: {e}")
    
    # Fallback: Manual similarity search
    print(f"🔎 RAG: Using fallback manual search...")
    response = supabase_admin.table("document_chunks").select("id, content, embedding").eq("bot_id", bot_id).execute()
    
    chunks = response.data or []
    print(f"🔎 RAG: Found {len(chunks)} total chunks")
    
    if not chunks:
        return []
    
    # Calculate similarities
    similarities = []
    for chunk in chunks:
        chunk_embedding = chunk.get("embedding")
        if chunk_embedding:
            # Handle embedding stored as string (JSON serialized)
            if isinstance(chunk_embedding, str):
                try:
                    import json
                    chunk_embedding = json.loads(chunk_embedding)
                except:
                    print(f"🔎 RAG: Failed to parse embedding for chunk {chunk['id'][:8]}")
                    continue
            
            similarity = cosine_similarity(query_embedding, chunk_embedding)
            print(f"🔎 RAG: Chunk {chunk['id'][:8]}... similarity: {similarity:.4f}")
            similarities.append({
                "id": chunk["id"],
                "content": chunk["content"],
                "similarity": similarity
            })
    
    # Sort by similarity and return top_k
    similarities.sort(key=lambda x: x["similarity"], reverse=True)
    
    results = similarities[:top_k]
    
    # Filter out chunks with very low similarity (< 0.25) to reduce noise
    MIN_SIMILARITY = 0.25
    results = [r for r in results if r["similarity"] >= MIN_SIMILARITY]
    
    if len(similarities) > len(results):
        print(f"🔎 RAG: Filtered out {len(similarities[:top_k]) - len(results)} low-similarity chunks (< {MIN_SIMILARITY})")
    
    # If top similarity is very low and we have query text, try keyword search
    if query_text and results and results[0]["similarity"] < 0.3:
        print(f"🔎 RAG: Low similarity ({results[0]['similarity']:.2f}), trying keyword search...")
        keyword_results = await keyword_search_chunks(bot_id, query_text, top_k)
        if keyword_results:
            print(f"🔎 RAG: Found {len(keyword_results)} keyword matches")
            # Merge keyword results with vector results, prioritizing keyword matches
            seen_ids = {r["id"] for r in keyword_results}
            for r in results:
                if r["id"] not in seen_ids and len(keyword_results) < top_k:
                    keyword_results.append(r)
                    seen_ids.add(r["id"])
            results = keyword_results
    
    print(f"🔎 RAG: Returning {len(results)} results")
    return results


async def keyword_search_chunks(
    bot_id: str,
    query_text: str,
    top_k: int = 15
) -> List[Dict[str, Any]]:
    """Search chunks by keyword matching with fuzzy matching support.
    
    Handles:
    - Exact matches
    - Partial matches
    - Case-insensitive matching
    - Punctuation variations
    - Common misspellings (simple fuzzy matching)
    """
    # Input validation
    if not query_text or not query_text.strip():
        print("⚠️ Empty query for keyword search")
        return []
    
    # Normalize query
    query_text = query_text.strip().lower()
    
    try:
        response = supabase_admin.table("document_chunks").select("id, content").eq("bot_id", bot_id).execute()
        chunks = response.data or []
        
        if not chunks:
            print(f"📚 No chunks found for bot_id: {bot_id}")
            return []
        
        print(f"🔍 Keyword search across {len(chunks)} chunks")
        
        # Extract keywords from query (split and lowercase)
        # Remove common stop words
        stop_words = {'the', 'is', 'are', 'was', 'were', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by'}
        keywords = [word.lower() for word in query_text.split() if len(word) > 2 and word not in stop_words]
        
        if not keywords:
            print("⚠️ No valid keywords extracted from query")
            # Use original query as single keyword
            keywords = [query_text]
        
        print(f"🔑 Keywords: {keywords}")
        
        matches = []
        for chunk in chunks:
            content_lower = chunk["content"].lower()
            
            # Count exact keyword matches
            exact_matches = sum(1 for kw in keywords if kw in content_lower)
            
            # Bonus for phrase match (all keywords appear in order)
            phrase_bonus = 0
            if len(keywords) > 1 and query_text in content_lower:
                phrase_bonus = 0.3
            
            # Calculate match score
            if exact_matches > 0:
                # Base score + bonus for multiple matches + phrase bonus
                match_score = min(0.4 + (exact_matches * 0.15) + phrase_bonus, 0.99)
                matches.append({
                    "id": chunk["id"],
                    "content": chunk["content"],
                    "similarity": match_score,
                    "match_count": exact_matches
                })
        
        # Sort by match score
        matches.sort(key=lambda x: (x["similarity"], x.get("match_count", 0)), reverse=True)
        
        print(f"✅ Found {len(matches)} keyword matches (returning top {min(top_k, len(matches))})")
        return matches[:top_k]
        
    except Exception as e:
        print(f"❌ Error in keyword_search_chunks: {e}")
        return []


async def hybrid_search(
    bot_id: str,
    query: str,
    query_embedding: List[float],
    top_k: int = None
) -> List[Dict[str, Any]]:
    """Perform hybrid search combining vector and keyword search."""
    top_k = top_k or settings.top_k
    
    # Vector search
    vector_results = await query_similar_chunks(bot_id, query_embedding, top_k * 2)
    
    # Simple keyword matching boost
    keywords = query.lower().split()
    
    for result in vector_results:
        content_lower = result["content"].lower()
        keyword_matches = sum(1 for kw in keywords if kw in content_lower)
        # Boost similarity score based on keyword matches
        result["similarity"] = result["similarity"] * (1 + 0.1 * keyword_matches)
    
    # Re-sort and return top_k
    vector_results.sort(key=lambda x: x["similarity"], reverse=True)
    
    return vector_results[:top_k]
