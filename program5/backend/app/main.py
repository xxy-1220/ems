import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import health
from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.middleware import TRACE_HEADER, TraceIdMiddleware
from app.tasks import build_scheduler

logger = logging.getLogger(__name__)

# 这些前缀永远不返回 SPA 页面，未命中时保持统一的 JSON 404
RESERVED_PREFIXES = ("api/", "uploads/", "assets/", "docs", "openapi.json", "healthz")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    logging.basicConfig(
        level=logging.DEBUG if settings.debug else logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    scheduler = None
    if settings.scheduler_enabled:
        scheduler = build_scheduler()
        scheduler.start()
        logger.info("scheduler started: %s jobs", len(scheduler.get_jobs()))
    logger.info("application started: env=%s version=%s", settings.env, settings.version)
    yield
    if scheduler is not None:
        scheduler.shutdown(wait=False)
    logger.info("application stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        docs_url=None if settings.is_prod else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_prod else "/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[TRACE_HEADER],
    )
    # TraceId 最后添加 => 最外层，保证异常响应也带 trace_id
    app.add_middleware(TraceIdMiddleware)

    register_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(api_router, prefix=settings.api_prefix)

    # 本地存储适配器（ADR-005）：/uploads 直出，生产由 Nginx 承接
    uploads_dir = Path(settings.storage_local_dir)
    uploads_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=str(uploads_dir)), name="uploads")

    _mount_frontend(app, settings)
    return app


def _mount_frontend(app: FastAPI, settings: Settings) -> None:
    """单端口部署：托管 `npm run build` 产物。

    静态资源挂 /assets；前端深链接不注册兜底路由（避免抢占后挂载的 API），
    而是在 404 处理器里按 Accept 回退到 index.html（见 core/errors.py）。
    """
    backend_dir = Path(__file__).resolve().parents[1]
    dist = (backend_dir / settings.frontend_dist_dir).resolve()
    index = dist / "index.html"
    if not index.is_file():
        logger.info("frontend dist not found, skip SPA mount: %s", dist)
        return

    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")
    app.state.spa = {"index": str(index), "reserved": RESERVED_PREFIXES}
    logger.info("frontend served from %s", dist)


app = create_app()
