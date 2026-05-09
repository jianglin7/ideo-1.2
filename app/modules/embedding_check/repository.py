import asyncio
import json
import logging
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from threading import RLock

import faiss
import numpy as np

from app.modules.embedding_check.config import settings
from app.core.exceptions import BadRequestException
from app.modules.embedding_check.client import batch_generate_embeddings, generate_embedding
from app.modules.ideology_eval import repository as lexicon_repository

logger = logging.getLogger(__name__)

_MODULE_DIR = Path(__file__).resolve().parent
_DATA_DIR = _MODULE_DIR / "data"
_INDEX_PATH = _DATA_DIR / "ideology_lexicon.faiss"
_META_PATH = _DATA_DIR / "ideology_lexicon_faiss_meta.json"

_rw_lock = RLock()
_rebuild_lock: asyncio.Lock | None = None

_index: faiss.Index | None = None
_meta: dict | None = None


@dataclass
class LexiconItem:
    keyword: str
    level1: str
    level2: str

    @property
    def text_for_embedding(self) -> str:
        # 纯关键词作为 embedding 输入（不拼接一/二级分类）
        return self.keyword


def _get_rebuild_lock() -> asyncio.Lock:
    global _rebuild_lock
    if _rebuild_lock is None:
        _rebuild_lock = asyncio.Lock()
    return _rebuild_lock


def _ensure_data_dir() -> None:
    _DATA_DIR.mkdir(parents=True, exist_ok=True)


def _collect_lexicon_items() -> list[LexiconItem]:
    data = lexicon_repository.get_data()
    items: list[LexiconItem] = []
    for l1 in data.categories:
        for l2 in l1.children:
            for keyword in l2.keywords:
                if keyword and keyword.strip():
                    items.append(LexiconItem(keyword=keyword.strip(), level1=l1.name, level2=l2.name))
    return items


def _compute_lexicon_hash(items: list[LexiconItem]) -> str:
    payload = [{"keyword": i.keyword, "level1": i.level1, "level2": i.level2} for i in items]
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(raw.encode("utf-8")).hexdigest()


def _load_from_disk() -> bool:
    global _index, _meta
    if not _INDEX_PATH.exists() or not _META_PATH.exists():
        return False

    try:
        meta = json.loads(_META_PATH.read_text(encoding="utf-8"))
        index = faiss.read_index(str(_INDEX_PATH))
        with _rw_lock:
            _meta = meta
            _index = index
        return True
    except Exception:
        logger.exception("加载 embedding_check 索引失败")
        return False


def _is_cache_loaded() -> bool:
    with _rw_lock:
        return _index is not None and _meta is not None


def get_status() -> dict:
    if not _is_cache_loaded():
        _load_from_disk()
    with _rw_lock:
        loaded = _index is not None and _meta is not None
        items_count = int(_index.ntotal) if _index is not None else 0
        meta = _meta or {}
        return {
            "enabled": settings.embedding_enabled,
            "cache_loaded": loaded,
            "items_count": items_count,
            "embedding_model": meta.get("model", settings.embedding_model),
            "lexicon_hash": meta.get("lexicon_hash", ""),
            "index_path": str(_INDEX_PATH),
            "meta_path": str(_META_PATH),
        }


async def rebuild_index() -> dict:
    if not settings.embedding_enabled:
        raise BadRequestException("EMBEDDING_ENABLED=false，无法构建索引")
    if not settings.embedding_base_url:
        raise BadRequestException("EMBEDDING_BASE_URL 未配置")

    async with _get_rebuild_lock():
        items = _collect_lexicon_items()
        if not items:
            raise BadRequestException("词库为空，无法构建 embedding 索引")

        texts = [i.text_for_embedding for i in items]
        embeddings = await batch_generate_embeddings(texts)
        if len(embeddings) != len(items):
            raise BadRequestException("embedding 返回数量与词库条目数量不一致")

        vectors = np.array(embeddings, dtype="float32")
        if vectors.ndim != 2:
            raise BadRequestException("embedding 返回维度异常")
        if vectors.shape[1] != settings.embedding_dimension:
            raise BadRequestException(
                f"embedding 维度不匹配，期望 {settings.embedding_dimension}，实际 {vectors.shape[1]}"
            )

        faiss.normalize_L2(vectors)
        index = faiss.IndexFlatIP(vectors.shape[1])
        index.add(vectors)

        lexicon_hash = _compute_lexicon_hash(items)
        meta = {
            "model": settings.embedding_model,
            "dimension": settings.embedding_dimension,
            "lexicon_hash": lexicon_hash,
            "index_type": "IndexFlatIP",
            "items": [
                {
                    "keyword": i.keyword,
                    "level1": i.level1,
                    "level2": i.level2,
                    "text_for_embedding": i.text_for_embedding,
                }
                for i in items
            ],
        }

        _ensure_data_dir()
        faiss.write_index(index, str(_INDEX_PATH))
        _META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

        with _rw_lock:
            global _index, _meta
            _index = index
            _meta = meta

        return {
            "status": "ok",
            "items_count": int(index.ntotal),
            "embedding_model": settings.embedding_model,
            "lexicon_hash": lexicon_hash,
            "index_path": str(_INDEX_PATH),
            "meta_path": str(_META_PATH),
        }


async def search_text(text: str, top_k: int, threshold: float) -> list[dict]:
    if not settings.embedding_enabled:
        raise BadRequestException("EMBEDDING_ENABLED=false，embedding 检测未启用")
    if not text.strip():
        return []

    if not _is_cache_loaded() and not _load_from_disk():
        raise BadRequestException("索引未构建，请先调用 /v2/embedding-check/ideology-lexicon/rebuild")

    with _rw_lock:
        index = _index
        meta = _meta

    if index is None or meta is None:
        raise BadRequestException("embedding 索引未就绪")
    if index.ntotal <= 0:
        return []

    query_embedding = await generate_embedding(text)
    query = np.array([query_embedding], dtype="float32")
    if query.shape[1] != settings.embedding_dimension:
        raise BadRequestException(
            f"query embedding 维度不匹配，期望 {settings.embedding_dimension}，实际 {query.shape[1]}"
        )

    faiss.normalize_L2(query)
    k = min(max(1, top_k), int(index.ntotal))
    scores, indices = index.search(query, k)

    results: list[dict] = []
    meta_items = meta.get("items", [])
    for score, idx in zip(scores[0], indices[0]):
        if idx < 0:
            continue
        sim = float(score)
        if sim < threshold:
            continue
        m = meta_items[idx]
        results.append(
            {
                "keyword": m["keyword"],
                "level1": m["level1"],
                "level2": m["level2"],
                "similarity": round(sim, 6),
            }
        )
    return results
