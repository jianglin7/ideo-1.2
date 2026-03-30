import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI
from apscheduler.schedulers.background import BackgroundScheduler
from app.api.v1.routes import analysis, blacklist, stance, value_judgment
from app.services import lexicon_filter, llm_client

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
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=handlers
)

scheduler = BackgroundScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动时：启动定时任务
    scheduler.add_job(
        lexicon_filter.reload_from_source,
        trigger="cron",
        hour=2,
        minute=0,
        id="lexicon_daily_reload"
    )
    scheduler.start()
    logging.info("定时任务已启动：每天 02:00 自动刷新词库")
    yield
    # 关闭时：停止定时任务和清理 HTTP 客户端
    scheduler.shutdown()
    await llm_client.close_http_client()


app = FastAPI(title="思政融入度检测 API", version="1.0.0", lifespan=lifespan)

app.include_router(analysis.router)
app.include_router(blacklist.router)
app.include_router(stance.router)
app.include_router(value_judgment.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
