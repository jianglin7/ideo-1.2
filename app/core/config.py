from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_max_concurrency: int = 20

    window_seconds: int = 120
    step_seconds: int = 60

    # 熔断配置
    circuit_breaker_failure_threshold: int = 10
    circuit_breaker_timeout_seconds: int = 60

    # 留空则启动时降级读本地种子文件
    lexicon_source_url: str = ""
    blacklist_source_url: str = ""

    data_dir: Path = Path(__file__).parent.parent / "data"

    @property
    def lexicon_seed_path(self) -> Path:
        return self.data_dir / "lexicon.json"

    @property
    def prompts_dir(self) -> Path:
        return Path(__file__).parent.parent.parent / "prompts"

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


def reload_settings():
    """重新加载配置"""
    global settings
    settings = Settings()
