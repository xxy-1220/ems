import os

# 测试期间关闭 APScheduler：后台任务会连接真实数据库，接口测试只走依赖覆盖
os.environ["SCHEDULER_ENABLED"] = "false"

from collections.abc import Callable, Iterator  # noqa: E402
from dataclasses import dataclass  # noqa: E402

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.crypto import encrypt_phone, phone_tail
from app.core.deps import require_ready_user, require_writer
from app.core.errors import BizError
from app.core.ratelimit import reset_login_guards
from app.core.response import ErrorCode, success
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.user import User, UserRole, UserStatus

probe = APIRouter()


@probe.get("/_probe/conflict")
def _conflict():
    raise BizError(ErrorCode.STATE_CONFLICT)


@probe.get("/_probe/restricted")
def _restricted():
    raise BizError(ErrorCode.ACCOUNT_RESTRICTED)


@probe.get("/_probe/echo")
def _echo(q: int) -> object:
    return success({"q": q})


@probe.get("/_probe/boom")
def _boom():
    raise RuntimeError("boom")


@probe.get("/_probe/protected")
def _protected(user: User = Depends(require_ready_user)) -> object:
    return success({"user_id": user.id})


@probe.get("/_probe/write")
def _write(user: User = Depends(require_writer)) -> object:
    return success({"user_id": user.id})


@pytest.fixture()
def engine() -> Iterator[Engine]:
    test_engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(test_engine)
    yield test_engine
    Base.metadata.drop_all(test_engine)
    test_engine.dispose()


@pytest.fixture()
def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


@pytest.fixture()
def db(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    with session_factory() as session:
        yield session


@dataclass(frozen=True)
class SeededUser:
    id: int
    student_no: str
    password: str


@pytest.fixture()
def user_factory(session_factory: sessionmaker[Session]) -> Callable[..., SeededUser]:
    counter = {"n": 0}

    def factory(
        *,
        student_no: str | None = None,
        password: str = "Passw0rd1",
        must_change_pwd: bool = False,
        status: UserStatus = UserStatus.ACTIVE,
        role: UserRole = UserRole.USER,
    ) -> SeededUser:
        counter["n"] += 1
        account = student_no or f"2023{counter['n']:04d}"
        phone = f"1380000{counter['n']:04d}"
        with session_factory() as session:
            user = User(
                student_no=account,
                password_hash=hash_password(password),
                must_change_pwd=must_change_pwd,
                nickname=f"用户{counter['n']}",
                college="计算机学院",
                grade="2023",
                campus_id=1,
                phone=encrypt_phone(phone),
                phone_tail=phone_tail(phone),
                status=status,
                role=role,
            )
            session.add(user)
            session.commit()
            return SeededUser(id=user.id, student_no=user.student_no, password=password)

    return factory


@pytest.fixture()
def app(engine: Engine, session_factory: sessionmaker[Session]) -> FastAPI:
    application = create_app()
    application.include_router(probe, prefix=get_settings().api_prefix)

    def _override_db() -> Iterator[Session]:
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    application.dependency_overrides[get_db] = _override_db
    return application


@pytest.fixture()
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def _reset_login_guards() -> Iterator[None]:
    reset_login_guards()
    yield
    reset_login_guards()
