from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-flash-lite-latest"
    local_llm_url: str | None = None
    local_llm_model: str = "qwen2.5vl:7b"
    llm_timeout_seconds: float = 15.0

    data_dir: Path = ROOT / "data"
    web_dist: Path = ROOT / "web" / "dist"
    max_concurrent_extractions: int = 3
    duplicate_window_days: int = 7

    @property
    def db_path(self) -> Path:
        return self.data_dir / "docintel.db"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "extraction_cache"

    @property
    def golden_dir(self) -> Path:
        return self.data_dir / "eval_fixtures"


@lru_cache
def get_settings() -> Settings:
    return Settings()
