import logging
from fastapi import FastAPI
from app.api.v1.routes import analysis, lexicon

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)

app = FastAPI(title="思政融入度检测 API", version="1.0.0")

app.include_router(analysis.router)
app.include_router(lexicon.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
