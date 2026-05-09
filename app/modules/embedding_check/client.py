"""
Embedding 向量生成：直接调用 OpenAI 兼容 POST /v1/embeddings，避免 openai SDK 与 pydantic 版本组合导致的序列化异常。
"""

import logging
from typing import List

import httpx

from app.modules.embedding_check.config import settings
from app.core.exceptions import ServiceUnavailableException

logger = logging.getLogger(__name__)

_http_client: httpx.AsyncClient | None = None


def _bearer_token() -> str:
    key = settings.embedding_api_key.get_secret_value()
    if key and key.strip():
        return key.strip()
    return "not-needed"


async def _get_http_client() -> httpx.AsyncClient:
    global _http_client
    if _http_client is None:
        _http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(120.0, connect=15.0),
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
    return _http_client


def _embeddings_url() -> str:
    base = (settings.embedding_base_url or "").rstrip("/")
    return f"{base}/embeddings"


async def _post_embeddings(payload: dict) -> dict:
    client = await _get_http_client()
    url = _embeddings_url()
    headers = {
        "Authorization": f"Bearer {_bearer_token()}",
        "Content-Type": "application/json",
    }
    try:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPStatusError as e:
        body = (e.response.text or "")[:500]
        logger.error("embedding HTTP %s: %s", e.response.status_code, body)
        raise ServiceUnavailableException(
            f"embedding 服务返回 {e.response.status_code}: {body or e.response.reason_phrase}"
        )
    except httpx.RequestError as e:
        logger.error("embedding 请求失败: %s", e)
        raise ServiceUnavailableException(f"embedding 服务不可用: {e}")


def _parse_embedding_response(body: dict) -> List[List[float]]:
    rows = body.get("data") or []
    if not rows:
        raise ServiceUnavailableException("embedding 响应缺少 data")
    rows = sorted(rows, key=lambda x: x.get("index", 0))
    out: List[List[float]] = []
    for row in rows:
        emb = row.get("embedding")
        if not isinstance(emb, list):
            raise ServiceUnavailableException("embedding 响应格式错误：embedding 非数组")
        out.append([float(x) for x in emb])
    return out


async def generate_embedding(text: str) -> List[float]:
    payload: dict = {
        "model": settings.embedding_model,
        "input": text,
    }
    if settings.embedding_dimension and settings.embedding_dimension > 0:
        payload["dimensions"] = settings.embedding_dimension
    body = await _post_embeddings(payload)
    vectors = _parse_embedding_response(body)
    if len(vectors) != 1:
        raise ServiceUnavailableException(f"embedding 期望 1 条，实际 {len(vectors)}")
    return vectors[0]


async def batch_generate_embeddings(texts: List[str]) -> List[List[float]]:
    if not texts:
        return []

    batch_size = max(1, settings.embedding_batch_size)
    all_embeddings: List[List[float]] = []

    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        payload: dict = {
            "model": settings.embedding_model,
            "input": batch,
        }
        if settings.embedding_dimension and settings.embedding_dimension > 0:
            payload["dimensions"] = settings.embedding_dimension
        body = await _post_embeddings(payload)
        vectors = _parse_embedding_response(body)
        if len(vectors) != len(batch):
            raise ServiceUnavailableException(
                f"embedding 批次返回 {len(vectors)} 条，期望 {len(batch)}"
            )
        all_embeddings.extend(vectors)

    return all_embeddings
