from pathlib import Path
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    llm_base_url: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = ""
    llm_max_concurrency: int = 20
    llm_max_retries: int = 3
    llm_retry_base_seconds: float = 1.0
    llm_http_connect_timeout_seconds: float = 10.0
    llm_http_read_timeout_seconds: float = 60.0
    llm_http_write_timeout_seconds: float = 10.0
    llm_http_pool_timeout_seconds: float = 5.0
    llm_http_max_connections: int = 100
    llm_http_max_keepalive_connections: int = 20
    request_timeout_seconds: float = 300.0
    ideology_timeout_seconds: float = 300.0
    stance_timeout_seconds: float = 300.0
    value_judgment_timeout_seconds: float = 300.0
    sensitive_timeout_seconds: float = 300.0
    sensitive_secondary_batch_size: int = 20
    value_judgment_review_batch_size: int = 15
    value_judgment_initial_batch_size: int = 50
    metrics_max_records: int = 10000

    window_seconds: int = 120
    step_seconds: int = 60

    # 熔断配置
    circuit_breaker_failure_threshold: int = 10
    circuit_breaker_timeout_seconds: int = 60

    # 留空则启动时降级读本地种子文件
    lexicon_source_url: str = ""
    blacklist_source_url: str = ""
    sensitive_source_url: str = ""

    data_dir: Path = Path(__file__).parent.parent / "data"

    @property
    def lexicon_seed_path(self) -> Path:
        return self.data_dir / "lexicon.json"

    @property
    def prompts_dir(self) -> Path:
        return Path(__file__).parent.parent / "prompts"

    @property
    def prompt_path(self) -> Path:
        return self.prompts_dir / "ideology_analysis.md"

    @property
    def blacklist_seed_path(self) -> Path:
        return self.data_dir / "blacklist.json"

    @property
    def sensitive_seed_path(self) -> Path:
        return self.data_dir / "sensitive.json"

    @property
    def sensitive_prompt_path(self) -> Path:
        return self.prompts_dir / "sensitive_secondary_check.md"

    @property
    def stance_prompt_path(self) -> Path:
        return self.prompts_dir / "stance_check.md"

    @property
    def value_judgment_prompt_path(self) -> Path:
        return self.prompts_dir / "value_judgment.md"

settings = Settings()


def reload_settings() -> None:
    """重新加载配置"""
    new_settings = Settings()
    # 原地更新，确保 `from app.core.config import settings` 的旧引用也能看到新值
    for field_name in Settings.model_fields:
        setattr(settings, field_name, getattr(new_settings, field_name))
