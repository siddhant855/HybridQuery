import os
from pathlib import Path
from functools import lru_cache
from typing import Any
import yaml
from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings
PROJECT_ROOT = Path(__file__).resolve().parent.parent

def _load_yaml_config() -> dict[str, Any]:
    config_path = PROJECT_ROOT / 'config.yaml'
    if not config_path.exists():
        return {}
    with open(config_path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f) or {}
_yaml = _load_yaml_config()

class LLMConfig(BaseSettings):
    router_model: str = 'llama-3.1-8b-instant'
    sql_model: str = 'llama-3.3-70b-versatile'
    synthesis_model: str = 'llama-3.3-70b-versatile'
    guard_model: str = 'llama-3.1-8b-instant'
    critic_model: str = 'llama-3.1-8b-instant'
    rag_model: str = 'llama-3.3-70b-versatile'
    temperature: float = 0.0
    max_tokens: int = 4096

class EmbeddingsConfig(BaseSettings):
    model: str = 'sentence-transformers/all-MiniLM-L6-v2'
    dimension: int = 384
    batch_size: int = 64

class IngestionConfig(BaseSettings):
    chunk_size: int = 512
    chunk_overlap: int = 50
    max_file_size_mb: int = 50
    supported_extensions: list[str] = ['.pdf', '.docx', '.xlsx', '.xls', '.csv']

class SQLConfig(BaseSettings):
    max_retries: int = 3
    query_timeout_seconds: int = 30
    max_rows: int = 500
    max_subquery_depth: int = 3

class RetrievalConfig(BaseSettings):
    top_k_schema: int = 15
    top_k_documents: int = 8
    rerank_top_k: int = 5
    bm25_weight: float = 0.3
    dense_weight: float = 0.7

class GuardrailsConfig(BaseSettings):
    pii_entities: list[str] = ['PHONE_NUMBER', 'EMAIL_ADDRESS', 'CREDIT_CARD', 'US_SSN', 'IP_ADDRESS']
    sensitive_columns: list[str] = []
    groundedness_threshold: float = 0.6
    injection_patterns: list[str] = ['ignore previous instructions', 'ignore all prior', 'you are now', 'disregard your', 'forget everything', 'new persona', 'act as if', 'pretend you are', 'system prompt', 'reveal your instructions']

class ObservabilityConfig(BaseSettings):
    enable_langfuse: bool = False
    log_queries: bool = True
    log_costs: bool = True

class Settings(BaseSettings):
    groq_api_key: str = Field(default='', alias='GROQ_API_KEY')
    internal_db_url: str = Field(default='sqlite:///hybridquery.db', alias='INTERNAL_DB_URL')
    langfuse_public_key: str = Field(default='', alias='LANGFUSE_PUBLIC_KEY')
    langfuse_secret_key: str = Field(default='', alias='LANGFUSE_SECRET_KEY')
    langfuse_host: str = Field(default='https://cloud.langfuse.com', alias='LANGFUSE_HOST')
    log_level: str = Field(default='INFO', alias='LOG_LEVEL')
    llm: LLMConfig = LLMConfig(**_yaml.get('llm', {}))
    embeddings: EmbeddingsConfig = EmbeddingsConfig(**_yaml.get('embeddings', {}))
    ingestion: IngestionConfig = IngestionConfig(**_yaml.get('ingestion', {}))
    sql: SQLConfig = SQLConfig(**_yaml.get('sql', {}))
    retrieval: RetrievalConfig = RetrievalConfig(**_yaml.get('retrieval', {}))
    guardrails: GuardrailsConfig = GuardrailsConfig(**_yaml.get('guardrails', {}))
    observability: ObservabilityConfig = ObservabilityConfig(**_yaml.get('observability', {}))
    model_config = {'env_file': str(PROJECT_ROOT / '.env'), 'env_file_encoding': 'utf-8', 'extra': 'ignore', 'populate_by_name': True}

@lru_cache(maxsize=1)
def get_settings() -> Settings:
    load_dotenv(PROJECT_ROOT / '.env')
    return Settings()
settings = get_settings()