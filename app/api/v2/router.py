from fastapi import APIRouter

from app.modules.blacklist import router as blacklist_router
from app.modules.embedding_check.router import router as embedding_check_router
from app.modules.ideology_eval import router as ideology_router
from app.modules.ideology_redline import router as ideology_redline_router
from app.modules.sensitive import router as sensitive_router
from app.modules.stance import router as stance_router
from app.modules.value_judgment import router as value_judgment_router

router = APIRouter(prefix="/v2")
router.include_router(ideology_router.router)
router.include_router(embedding_check_router)
router.include_router(blacklist_router.router)
router.include_router(stance_router.router)
router.include_router(value_judgment_router.router)
router.include_router(sensitive_router.router)
router.include_router(ideology_redline_router.router)
