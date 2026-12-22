from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """One local workspace server. Model downloads never run implicitly."""

    model_config = SettingsConfigDict(env_prefix="VEGRAG_", env_file=".env", extra="ignore")
    data_dir: Path = Path(".var/evidence")
    model_dir: Path = Path("models")
    mode: Literal["lexical", "dense", "sparse", "hybrid", "bge", "dense_lexical"] = "lexical"
    rerank: bool = False
    device: Literal["cpu", "cuda", "mps"] = "cpu"
    fusion: Literal["rrf", "weighted"] = "rrf"
    qdrant_url: str | None = None
    redis_url: str | None = None
    generator: Literal["extractive", "ollama"] = "extractive"
    ollama_url: str = "http://127.0.0.1:11434"
    model: str = "qwen2.5:7b-instruct"
    context_tokens: int = Field(default=4096, ge=2048, le=32768)
    tokenizer_dir: Path | None = None
    top_k: int = Field(default=8, ge=1, le=30)
    ocr: bool = True
    max_pages: int = Field(default=500, ge=1, le=3000)
    max_upload_mb: int = Field(default=40, ge=1, le=500)
    max_documents: int = Field(default=20, ge=1, le=100)
    ingest_timeout: int = Field(default=1200, ge=10)
    session_ttl_hours: int = Field(default=24, ge=1, le=720)
    max_queries: int = Field(default=4, ge=1, le=32)
    static_dir: Path = Path("frontend/dist")

    @model_validator(mode="after")
    def validate_options(self) -> "Settings":
        if self.generator == "ollama" and not self.ollama_url.startswith(("http://", "https://")):
            raise ValueError("VEGRAG_OLLAMA_URL requires http(s)")
        return self
