"""Embedding 检测模块专用配置（仅从本模块读取，不写入 app.core.config）。"""

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_DIR = Path(__file__).resolve().parent.parent.parent
ROOT_DIR = APP_DIR.parent


class EmbeddingCheckSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    embedding_enabled: bool = False
    embedding_base_url: str = ""
    embedding_api_key: SecretStr = SecretStr("")
    embedding_model: str = "BAAI/bge-m3"
    embedding_dimension: int = 1024
    embedding_batch_size: int = 32
    embedding_default_threshold: float = 0.72
    embedding_default_top_k: int = 5


settings = EmbeddingCheckSettings()


def reload_embedding_check_settings() -> None:
    new = EmbeddingCheckSettings()
    for field_name in EmbeddingCheckSettings.model_fields:
        setattr(settings, field_name, getattr(new, field_name))
