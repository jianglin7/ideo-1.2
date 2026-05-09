from pathlib import Path
from pydantic import BaseModel, SecretStr
from pydantic_settings import BaseSettings, JsonConfigSettingsSource, SettingsConfigDict

APP_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = APP_DIR.parent


class BusinessLimitsConfig(BaseModel):
    max_segments: int = 10000
    max_window_seconds: int = 600
    max_segment_text_length_short: int = 5000
    max_segment_text_length_long: int = 10000


class TimeoutsConfig(BaseModel):
    request_timeout_seconds: float = 300.0
    ideology_eval_timeout_seconds: float = 300.0
    stance_timeout_seconds: float = 300.0
    value_judgment_timeout_seconds: float = 300.0
    sensitive_timeout_seconds: float = 300.0
    ideology_redline_timeout_seconds: float = 300.0


class CircuitBreakerConfig(BaseModel):
    failure_threshold: int = 10
    timeout_seconds: int = 60


class LLMRetryConfig(BaseModel):
    max_retries: int = 3
    retry_base_seconds: float = 1.0


class LLMHttpClientConfig(BaseModel):
    connect_timeout_seconds: float = 10.0
    read_timeout_seconds: float = 60.0
    write_timeout_seconds: float = 10.0
    pool_timeout_seconds: float = 5.0
    max_connections: int = 100
    max_keepalive_connections: int = 20


class BatchConfig(BaseModel):
    sensitive_secondary_batch_size: int = 20
    value_judgment_review_batch_size: int = 15
    value_judgment_initial_batch_size: int = 50


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        json_file=ROOT_DIR / "config.json",
        json_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls,
        init_settings,
        env_settings,
        dotenv_settings,
        file_secret_settings,
    ):
        # 优先级：初始化参数 > 环境变量 > .env > config.json > secrets
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            JsonConfigSettingsSource(settings_cls),
            file_secret_settings,
        )

    llm_base_url: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = ""
    llm_max_concurrency: int = 20
    metrics_max_records: int = 10000

    # 低频业务配置（默认来自代码，也可由 config.json 覆盖）
    business_limits: BusinessLimitsConfig = BusinessLimitsConfig()
    timeouts: TimeoutsConfig = TimeoutsConfig()
    circuit_breaker: CircuitBreakerConfig = CircuitBreakerConfig()
    llm_retry: LLMRetryConfig = LLMRetryConfig()
    llm_http_client: LLMHttpClientConfig = LLMHttpClientConfig()
    batch: BatchConfig = BatchConfig()

    window_seconds: int = 120
    step_seconds: int = 60

    # 留空则启动时降级读本地种子文件
    ideology_lexicon_source_url: str = ""
    blacklist_source_url: str = ""
    sensitive_source_url: str = ""
    ideology_redline_rules_source_url: str = ""

    data_dir: Path = APP_DIR / "data"

    ideology_redline_context_window_segments: int = 3

    @property
    def ideology_lexicon_seed_path(self) -> Path:
        return self.data_dir / "ideology_lexicon.json"

    @property
    def prompts_dir(self) -> Path:
        return APP_DIR / "prompts"

    @property
    def ideology_eval_prompt_path(self) -> Path:
        return self.prompts_dir / "ideology_eval.md"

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

    @property
    def ideology_redline_rules_seed_path(self) -> Path:
        return self.data_dir / "ideology_redline_rules.json"

    @property
    def ideology_redline_stance_prompt_path(self) -> Path:
        return self.prompts_dir / "ideology_redline_stance_check.md"

    @property
    def ideology_redline_context_prompt_path(self) -> Path:
        return self.prompts_dir / "ideology_redline_context_check.md"

settings = Settings()


def reload_settings() -> None:
    """重新加载配置"""
    new_settings = Settings()
    for field_name in Settings.model_fields:
        setattr(settings, field_name, getattr(new_settings, field_name))
