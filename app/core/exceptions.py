from fastapi import HTTPException


class ServiceUnavailableException(HTTPException):
    """服务不可用异常（503）"""
    def __init__(self, detail: str = "服务暂时不可用"):
        super().__init__(status_code=503, detail=detail)


class BadRequestException(HTTPException):
    """业务逻辑错误异常（400）"""
    def __init__(self, detail: str):
        super().__init__(status_code=400, detail=detail)


class NotFoundException(HTTPException):
    """资源不存在异常（404）"""
    def __init__(self, detail: str):
        super().__init__(status_code=404, detail=detail)
