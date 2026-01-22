from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # App
    app_name: str = "UniverBot API"
    debug: bool = False
    port: int = 8000
    
    # Supabase
    supabase_url: str
    supabase_key: str
    supabase_service_role_key: str
    
    # JWT
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    
    # LLM Providers
    cerebras_api_key: str = ""
    gemini_api_key: str
    groq_api_key: str = ""
    cohere_api_key: str = ""
    
    # Embedding Service (Microservice)
    embedding_service_url: str = "https://univerbot-embdedding.koyeb.app"  # URL of the embedding microservice
    embedding_dimension: int = 384  # Dimension for all-MiniLM-L6-v2
    embedding_provider: str = "microservice"  # "microservice" or "local" for local sentence-transformers
    
    # Local Embedding (if not using microservice)
    embedding_model: str = "all-MiniLM-L6-v2"  # Used only if embedding_provider="local"
    
    # RAG Settings
    chunk_size: int = 500
    chunk_overlap: int = 50
    top_k: int = 7
    
    # CORS
    cors_origins: str = "*"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
