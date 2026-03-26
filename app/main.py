import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from apscheduler.schedulers.background import BackgroundScheduler
from app.api.v1.routes import analysis, lexicon, blacklist, stance
from app.services import lexicon_filter, llm_client

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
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
app.include_router(lexicon.router)
app.include_router(blacklist.router)
app.include_router(stance.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
