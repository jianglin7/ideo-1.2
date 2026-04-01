import uuid
import time
import logging
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from contextvars import ContextVar

logger = logging.getLogger(__name__)

# 请求级别的 request_id
request_id_var: ContextVar[str] = ContextVar('request_id', default=None)


class RequestIDMiddleware(BaseHTTPMiddleware):
    """为每个请求添加唯一的 request_id"""

    async def dispatch(self, request: Request, call_next):
        # 生成或获取 request_id
        request_id = request.headers.get('X-Request-ID', str(uuid.uuid4()))
        request_id_var.set(request_id)

        # 记录请求开始
        start_time = time.time()
        logger.info(f"[{request_id}] {request.method} {request.url.path} - 开始")

        # 处理请求
        response = await call_next(request)

        # 记录请求结束
        duration = time.time() - start_time
        logger.info(f"[{request_id}] {request.method} {request.url.path} - 完成 ({response.status_code}) {duration:.3f}s")

        # 在响应头中返回 request_id
        response.headers['X-Request-ID'] = request_id
        return response


def get_request_id() -> str:
    """获取当前请求的 request_id"""
    return request_id_var.get() or "unknown"
