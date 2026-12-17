from pathlib import Path

import yaml
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)
    data_dir: Path = Path("data")
    api_keys: SecretStr = SecretStr("")
    demo: bool = True
    allow_local_pg_fixture: bool = False
    database_url: SecretStr = SecretStr("")
    tables: dict[str, list[str]] = {}
    cors: list[str] = []
    max_rows: int = Field(100, ge=1, le=500)
    timeout: int = Field(20, ge=1, le=90)
    rate: int = Field(60, ge=1)
    max_bytes: int = Field(5_000_000, ge=1024, le=20000000)
    chunk_size: int = Field(512, ge=64, le=4096)
    chunk_overlap: int = Field(50, ge=0)
    top_k: int = Field(5, ge=1, le=20)
    min_score: float = Field(0.24, ge=0, le=1)
    groq_api_key: SecretStr = SecretStr("")
    review_excerpts: bool = False
    sql_model: str = "openai/gpt-oss-120b"
    input_per_million: float | None = Field(None, ge=0)
    output_per_million: float | None = Field(None, ge=0)
    embedding_url: str = ""
    embedding_model: str = "all-minilm"
    langfuse_host: str = ""
    langfuse_public_key: SecretStr = SecretStr("")
    langfuse_secret_key: SecretStr = SecretStr("")

    @model_validator(mode="after")
    def validate_config(self):
        if self.review_excerpts and not self.groq_api_key.get_secret_value():
            raise ValueError("Excerpt review requires a model key")
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("Invalid overlap")
        if not self.demo and not self.keys:
            raise ValueError("Configure API_KEYS")
        if any(len(k) < 24 for k in self.keys):
            raise ValueError("Use long random API keys")
        return self

    @property
    def keys(self) -> list[str]:
        return [s.strip() for s in self.api_keys.get_secret_value().split(",") if s.strip()]


def load_settings():
    path = Path("config.yaml")
    defaults = yaml.safe_load(path.read_text()) if path.exists() else {}
    # File defaults sit below environment and dotenv overrides.
    cfg = Settings()
    return Settings.model_validate(
        {**cfg.model_dump(), **{k: v for k, v in defaults.items() if k not in cfg.model_fields_set}}
    )
