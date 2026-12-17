from fastapi import APIRouter

from app.api import admin, auth, bid, claim, favorite, file, item, meta, notification, order, report, search, user

# 业务路由按模块逐步挂载，前缀统一 /api/v1（见 AGENTS.md 第 6 节）
api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(user.router)
api_router.include_router(meta.router)
api_router.include_router(item.router)
api_router.include_router(file.router)
api_router.include_router(search.router)
api_router.include_router(claim.router)
api_router.include_router(bid.router)
api_router.include_router(order.router)
api_router.include_router(notification.router)
api_router.include_router(report.router)
api_router.include_router(favorite.router)
api_router.include_router(admin.router)
