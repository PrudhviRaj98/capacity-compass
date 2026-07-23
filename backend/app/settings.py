"""Runtime configuration, read from the environment.

Nothing here has a secret in it - the dataset is pseudonymized and the API is
read-only - but the CORS allow-list is deliberately explicit rather than ``*``
so that a deployment cannot accidentally become callable from anywhere.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="COMPASS_", env_file=".env", extra="ignore")

    database_path: Path = Field(
        default=BACKEND_ROOT / "capacity.db",
        description="SQLite read model produced by `python -m etl.build_db`.",
    )
    cors_origins: list[str] = Field(
        default=["http://localhost:5173", "http://127.0.0.1:5173"],
        description="Exact origins allowed to call the API.",
    )
    max_page_size: int = Field(default=200, ge=1, le=1000)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        """Accept a comma-separated string so the value is easy to set in a dashboard."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
