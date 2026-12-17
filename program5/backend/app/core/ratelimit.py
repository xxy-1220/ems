"""登录风控：进程内实现（单实例够用），多实例部署时替换为 Redis。"""

import threading
import time
from collections import defaultdict, deque

from app.core.config import get_settings


class SlidingWindowLimiter:
    def __init__(self, max_events: int, window_seconds: int) -> None:
        self._max_events = max_events
        self._window = window_seconds
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            bucket = self._events[key]
            while bucket and now - bucket[0] > self._window:
                bucket.popleft()
            if len(bucket) >= self._max_events:
                return False
            bucket.append(now)
            return True

    def reset_all(self) -> None:
        with self._lock:
            self._events.clear()


class FailureLock:
    def __init__(self, max_failures: int, lock_seconds: int) -> None:
        self._max_failures = max_failures
        self._lock_seconds = lock_seconds
        self._failures: dict[str, int] = {}
        self._locked_until: dict[str, float] = {}
        self._lock = threading.Lock()

    def lock_remaining(self, key: str) -> int:
        with self._lock:
            until = self._locked_until.get(key, 0.0)
            remaining = until - time.monotonic()
            if remaining > 0:
                return int(remaining) + 1
            self._locked_until.pop(key, None)
            return 0

    def record_failure(self, key: str) -> None:
        with self._lock:
            count = self._failures.get(key, 0) + 1
            self._failures[key] = count
            if count >= self._max_failures:
                self._locked_until[key] = time.monotonic() + self._lock_seconds
                self._failures[key] = 0

    def clear(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)
            self._locked_until.pop(key, None)

    def reset_all(self) -> None:
        with self._lock:
            self._failures.clear()
            self._locked_until.clear()


_failure_lock: FailureLock | None = None
_rate_limiter: SlidingWindowLimiter | None = None
_upload_limiter: SlidingWindowLimiter | None = None
_guard_lock = threading.Lock()


def login_failure_lock() -> FailureLock:
    global _failure_lock
    with _guard_lock:
        if _failure_lock is None:
            settings = get_settings()
            _failure_lock = FailureLock(settings.login_max_failures, settings.login_lock_minutes * 60)
        return _failure_lock


def login_rate_limiter() -> SlidingWindowLimiter:
    global _rate_limiter
    with _guard_lock:
        if _rate_limiter is None:
            settings = get_settings()
            _rate_limiter = SlidingWindowLimiter(settings.login_rate_per_minute, settings.login_rate_window_seconds)
        return _rate_limiter


def upload_rate_limiter() -> SlidingWindowLimiter:
    """图片上传 30 次/分钟/用户（接口表 API-FILE-01 约定 42901）。"""
    global _upload_limiter
    with _guard_lock:
        if _upload_limiter is None:
            _upload_limiter = SlidingWindowLimiter(30, 60)
        return _upload_limiter


def reset_login_guards() -> None:
    login_failure_lock().reset_all()
    login_rate_limiter().reset_all()
    upload_rate_limiter().reset_all()
