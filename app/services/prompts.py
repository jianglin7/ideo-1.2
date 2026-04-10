import logging
from app.core.config import settings

logger = logging.getLogger(__name__)


def load_prompt(filename: str) -> str:
    """加载提示词文件"""
    path = settings.prompts_dir / filename
    if path.exists():
        content = path.read_text(encoding="utf-8")
        logger.info(f"✓ 提示词加载成功: {filename} ({len(content)} 字符)")
        return content
    logger.warning(f"✗ 提示词文件不存在: {path}")
    return ""
