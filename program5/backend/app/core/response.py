from enum import IntEnum
from typing import Any, Generic, TypeVar

from pydantic import BaseModel

from app.core.trace import current_trace_id

T = TypeVar("T")


class ErrorCode(IntEnum):
    """错误码固定集合，新增码需先改架构文档，禁止随手扩展。"""

    OK = 0
    BAD_REQUEST = 40001
    UNAUTHORIZED = 40101
    TOKEN_EXPIRED = 40102
    FORBIDDEN = 40301
    ACCOUNT_RESTRICTED = 40302
    NOT_FOUND = 40401
    STATE_CONFLICT = 40901
    DUPLICATE = 40902
    VALIDATION = 42201
    RATE_LIMITED = 42901
    INTERNAL = 50000


HTTP_STATUS_BY_CODE: dict[int, int] = {
    ErrorCode.OK: 200,
    ErrorCode.BAD_REQUEST: 400,
    ErrorCode.UNAUTHORIZED: 401,
    ErrorCode.TOKEN_EXPIRED: 401,
    ErrorCode.FORBIDDEN: 403,
    ErrorCode.ACCOUNT_RESTRICTED: 403,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.STATE_CONFLICT: 409,
    ErrorCode.DUPLICATE: 409,
    ErrorCode.VALIDATION: 422,
    ErrorCode.RATE_LIMITED: 429,
    ErrorCode.INTERNAL: 500,
}


class ApiResponse(BaseModel, Generic[T]):
    """统一响应体：{code, message, data, trace_id}。"""

    code: int = 0
    message: str = "ok"
    data: T | None = None
    trace_id: str = ""


def success(data: Any = None, message: str = "ok") -> ApiResponse[Any]:
    return ApiResponse(code=ErrorCode.OK, message=message, data=data, trace_id=current_trace_id())


def failure(code: int, message: str, data: Any = None) -> ApiResponse[Any]:
    return ApiResponse(code=int(code), message=message, data=data, trace_id=current_trace_id())


def http_status_of(code: int) -> int:
    return HTTP_STATUS_BY_CODE.get(int(code), 500)
