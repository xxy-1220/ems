import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.response import ErrorCode, failure, http_status_of

logger = logging.getLogger(__name__)


def _spa_index(request: Request) -> str | None:
    """浏览器直连前端深链接时回退到 index.html（单端口部署）。

    仅对 Accept: text/html 且非 /api、/uploads、/docs 等保留前缀的 404 生效，
    避免影响接口客户端与缺失的静态资源。
    """
    spa = getattr(request.app.state, "spa", None)
    if not spa:
        return None
    path = request.url.path.lstrip("/")
    if any(path == prefix.rstrip("/") or path.startswith(prefix) for prefix in spa["reserved"]):
        return None
    if "text/html" not in request.headers.get("accept", ""):
        return None
    return spa["index"]


class BizError(Exception):
    """业务异常：路由与 service 只抛这个，由统一处理器转成响应体。"""

    def __init__(self, code: ErrorCode | int, message: str | None = None, data=None) -> None:
        self.code = int(code)
        self.message = message or _DEFAULT_MESSAGE.get(self.code, "请求处理失败")
        self.data = data
        super().__init__(self.message)


_DEFAULT_MESSAGE: dict[int, str] = {
    ErrorCode.BAD_REQUEST: "请求参数不合法",
    ErrorCode.UNAUTHORIZED: "未登录或凭证无效",
    ErrorCode.TOKEN_EXPIRED: "登录已过期，请重新登录",
    ErrorCode.FORBIDDEN: "无权执行该操作",
    ErrorCode.ACCOUNT_RESTRICTED: "账号受限或封禁",
    ErrorCode.NOT_FOUND: "资源不存在",
    ErrorCode.STATE_CONFLICT: "当前状态已变化，请刷新后重试",
    ErrorCode.DUPLICATE: "已存在相同记录",
    ErrorCode.VALIDATION: "参数校验未通过",
    ErrorCode.RATE_LIMITED: "操作过于频繁，请稍后再试",
    ErrorCode.INTERNAL: "服务器开小差了，请稍后再试",
}


def _json(code: int, message: str, data=None) -> JSONResponse:
    status = http_status_of(code)
    body = failure(code, message, data)
    return JSONResponse(status_code=status, content=body.model_dump())


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(BizError)
    async def _biz_error(_: Request, exc: BizError) -> JSONResponse:
        return _json(exc.code, exc.message, exc.data)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {"field": ".".join(str(x) for x in err.get("loc", ())[1:]), "reason": err.get("msg", "")}
            for err in exc.errors()
        ]
        return _json(ErrorCode.VALIDATION, _DEFAULT_MESSAGE[ErrorCode.VALIDATION], details)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse | FileResponse:
        if exc.status_code == 404:
            index = _spa_index(request)
            if index is not None:
                return FileResponse(index)
        mapping = {401: ErrorCode.UNAUTHORIZED, 403: ErrorCode.FORBIDDEN, 404: ErrorCode.NOT_FOUND, 429: ErrorCode.RATE_LIMITED}
        code = mapping.get(exc.status_code, ErrorCode.BAD_REQUEST if exc.status_code < 500 else ErrorCode.INTERNAL)
        return _json(code, str(exc.detail) if exc.detail else _DEFAULT_MESSAGE.get(code, "请求处理失败"))

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error: %s", exc)
        return _json(ErrorCode.INTERNAL, _DEFAULT_MESSAGE[ErrorCode.INTERNAL])
