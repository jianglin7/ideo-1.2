import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from contextlib import asynccontextmanager
from typing import AsyncIterator
from fastapi import FastAPI
from apscheduler.schedulers.background import BackgroundScheduler
from app.api.v2 import router as v2_router
from app.modules.ideology_eval import repository as lexicon_filter
from app.modules.blacklist import repository as blacklist_filter
from app.modules.sensitive import repository as sensitive_filter
from app.modules.ideology_redline import repository as redline_rule_filter
from app.infra.llm import client as llm_client

# 配置日志轮转
log_dir = Path("logs")
log_dir.mkdir(exist_ok=True)

handlers = [
    logging.StreamHandler(),  # 控制台输出
    RotatingFileHandler(
        log_dir / "app.log",
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=3,  # 保留 3 个备份
        encoding="utf-8"
    )
]

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=handlers
)

# 屏蔽第三方库的 DEBUG 日志
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)

scheduler = BackgroundScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # 启动时：启动定时任务
    scheduler.add_job(
        lexicon_filter.reload_from_source,
        trigger="cron",
        hour=2,
        minute=0,
        id="lexicon_daily_reload"
    )
    scheduler.add_job(
        blacklist_filter.reload_from_source,
        trigger="cron",
        hour=2,
        minute=0,
        id="blacklist_daily_reload"
    )
    scheduler.add_job(
        sensitive_filter.reload_from_source,
        trigger="cron",
        hour=2,
        minute=0,
        id="sensitive_daily_reload"
    )
    scheduler.add_job(
        redline_rule_filter.reload_from_source,
        trigger="cron",
        hour=2,
        minute=0,
        id="ideology_redline_rules_daily_reload"
    )
    scheduler.start()
    logging.info("定时任务已启动：每天 02:00 自动刷新词库、黑名单、敏感词库、思政红线规则库")

    try:
        yield
    finally:
        # 关闭时：停止定时任务和清理 HTTP 客户端
        logging.info("正在关闭服务...")
        try:
            scheduler.shutdown(wait=False)
        except Exception as e:
            logging.error(f"关闭定时任务失败: {e}")

        try:
            await llm_client.close_http_client()
        except Exception as e:
            logging.error(f"关闭 HTTP 客户端失败: {e}")

        logging.info("服务已关闭")


app = FastAPI(title="思政融入度检测 API", version="1.0.0", lifespan=lifespan)

# 添加请求 ID 中间件
from app.middleware.request_id import RequestIDMiddleware
app.add_middleware(RequestIDMiddleware)

# 添加 API 限流（压测时可注释此部分）
# from slowapi import Limiter, _rate_limit_exceeded_handler
# from slowapi.util import get_remote_address
# from slowapi.errors import RateLimitExceeded

# 限流配置：300次/分钟 = 5 req/s
# limiter = Limiter(key_func=get_remote_address, default_limits=["300/minute"])
# app.state.limiter = limiter
# app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.include_router(v2_router.router)


@app.get("/health")
def health() -> dict:
    from app.infra.llm.circuit_breaker import circuit_breaker
    from app.modules.ideology_eval import repository as lexicon_filter
    from app.modules.blacklist import repository as blacklist_filter
    from app.modules.sensitive import repository as sensitive_filter
    from app.modules.ideology_redline import repository as redline_rule_filter
    from app.modules.embedding_check.repository import get_status as embedding_check_status

    return {
        "status": "ok",
        "llm": {
            "circuit_breaker": "open" if circuit_breaker.is_open else "closed",
            "failure_count": circuit_breaker.failure_count
        },
        "lexicon": {
            "loaded": len(lexicon_filter.get_data().categories) > 0,
            "categories_count": len(lexicon_filter.get_data().categories)
        },
        "blacklist": {
            "loaded": len(blacklist_filter.get_data().categories) > 0,
            "categories_count": len(blacklist_filter.get_data().categories)
        },
        "sensitive": {
            "loaded": len(sensitive_filter.get_data().categories) > 0,
            "categories_count": len(sensitive_filter.get_data().categories)
        },
        "ideology_redline_rules": {
            "loaded": len(redline_rule_filter.get_data().rules) > 0,
            "rules_count": len(redline_rule_filter.get_data().rules)
        },
        "embedding_check": embedding_check_status(),
    }
