from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_max_concurrency: int = 20

    window_seconds: int = 120
    step_seconds: int = 60

    # 熔断配置
    circuit_breaker_failure_threshold: int = 10
    circuit_breaker_timeout_seconds: int = 60

    # 留空则启动时降级读本地种子文件
    lexicon_source_url: str = ""

    data_dir: Path = Path(__file__).parent.parent / "data"

    @property
    def lexicon_seed_path(self) -> Path:
        return self.data_dir / "lexicon.json"

    @property
    def prompt_path(self) -> Path:
        return Path(__file__).parent.parent.parent / "prompts" / "ideology_analysis.md"


settings = Settings()


def reload_settings():
    """重新加载配置"""
    global settings
    settings = Settings()
