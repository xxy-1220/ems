"""定时任务：随应用启动（APScheduler），与用户操作共用乐观锁，冲突只回滚单条。"""

import logging
from collections.abc import Callable

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.services import admin as admin_service
from app.services import order as order_service

logger = logging.getLogger(__name__)


def _run(name: str, job: Callable[[Session], int]) -> None:
    with SessionLocal() as db:
        try:
            handled = job(db)
            if handled:
                logger.info("task %s handled %s records", name, handled)
        except Exception:
            db.rollback()
            logger.exception("task %s failed", name)


def build_scheduler() -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        lambda: _run("order:release", order_service.release_expired_reservations),
        "interval",
        minutes=10,
        id="order:release",
    )
    scheduler.add_job(
        lambda: _run("bid:auto_confirm", order_service.auto_confirm_bids),
        "interval",
        minutes=10,
        id="bid:auto_confirm",
    )
    scheduler.add_job(
        lambda: _run("order:single_settle", order_service.settle_single_confirm),
        "interval",
        hours=1,
        id="order:single_settle",
    )
    scheduler.add_job(
        lambda: _run("item:expire", admin_service.expire_items),
        "interval",
        hours=1,
        id="item:expire",
    )
    scheduler.add_job(
        lambda: _run("user:penalty_expired", admin_service.adjust_violation_expiry),
        "interval",
        hours=1,
        id="user:penalty_expired",
    )
    return scheduler
