from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ULTRAVISION_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    api_token: SecretStr = Field(min_length=32)
    upstream_url: str = "https://www.topvision.gr/dioriga/"
    upstream_timeout_seconds: float = Field(default=8.0, gt=0, le=30)
    ocr_timeout_seconds: float = Field(default=5.0, gt=0, le=30)
    ocr_debug_dir: Path | None = None
    ocr_preprocessing_enabled: bool = True
    status_timeout_seconds: float = Field(default=15.0, gt=0, le=60)
    minimum_ocr_confidence: float = Field(default=65.0, ge=0, le=100)
    maximum_image_bytes: int = Field(default=1_000_000, ge=10_000, le=10_000_000)


@lru_cache
def get_settings() -> Settings:
    return Settings()
