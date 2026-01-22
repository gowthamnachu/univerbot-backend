import asyncio
import sys
sys.path.insert(0, '.')

from app.db import supabase_admin
from app.services.embeddings import generate_embeddings, store_embeddings

async def train():
    bot_id = 'b64ea969-ff9d-4614-bcf5-84ed8eea7c16'
    response = supabase_admin.table('document_chunks').select('id, content').eq('bot_id', bot_id).execute()
    chunks = response.data or []
    print(f'Found {len(chunks)} chunks to train')
    for i, chunk in enumerate(chunks):
        print(f'Processing {i+1}/{len(chunks)}...')
        embedding = await generate_embeddings(chunk['content'])
        await store_embeddings(chunk['id'], embedding)
        print(f'  Stored embedding for chunk {i+1}')
    print('Done!')

if __name__ == '__main__':
    asyncio.run(train())
