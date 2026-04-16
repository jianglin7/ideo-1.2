from enum import Enum
from fastapi import HTTPException


class ErrorCode(str, Enum):
    INVALID_INPUT = "E1001"
    RESOURCE_NOT_FOUND = "E1004"
    LLM_UNAVAILABLE = "E2001"
    CIRCUIT_BREAKER_OPEN = "E2002"
    REQUEST_TIMEOUT = "E3001"
    INTERNAL_ERROR = "E9999"


class APIException(HTTPException):
    """统一业务异常，返回结构: {"code": "...", "message": "..."}"""

    def __init__(self, code: ErrorCode, message: str, status_code: int | None = None):
        self.code = code
        self.message = message
        super().__init__(
            status_code=status_code or self.get_status_code(code),
            detail={"code": code.value, "message": message},
        )

    @staticmethod
    def get_status_code(code: ErrorCode) -> int:
        mapping = {
            ErrorCode.INVALID_INPUT: 400,
            ErrorCode.RESOURCE_NOT_FOUND: 404,
            ErrorCode.LLM_UNAVAILABLE: 503,
            ErrorCode.CIRCUIT_BREAKER_OPEN: 503,
            ErrorCode.REQUEST_TIMEOUT: 504,
            ErrorCode.INTERNAL_ERROR: 500,
        }
        return mapping.get(code, 500)


class ServiceUnavailableException(APIException):
    """服务不可用异常（503）"""

    def __init__(self, detail: str = "服务暂时不可用", code: ErrorCode = ErrorCode.LLM_UNAVAILABLE):
        super().__init__(code=code, message=detail)


class CircuitBreakerOpenException(ServiceUnavailableException):
    """熔断器开启异常（503）"""

    def __init__(self, detail: str = "LLM 服务熔断中，请稍后重试"):
        super().__init__(detail=detail, code=ErrorCode.CIRCUIT_BREAKER_OPEN)


class BadRequestException(APIException):
    """业务逻辑错误异常（400）"""

    def __init__(self, detail: str):
        super().__init__(code=ErrorCode.INVALID_INPUT, message=detail)


class NotFoundException(APIException):
    """资源不存在异常（404）"""

    def __init__(self, detail: str):
        super().__init__(code=ErrorCode.RESOURCE_NOT_FOUND, message=detail)


class RequestTimeoutException(APIException):
    """请求超时异常（504）"""

    def __init__(self, detail: str = "请求处理超时，请稍后重试"):
        super().__init__(code=ErrorCode.REQUEST_TIMEOUT, message=detail)
