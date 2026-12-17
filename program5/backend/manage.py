"""开发入口：`python manage.py runserver`。

子命令：
- runserver [addr:port]   启动开发服务器（默认 127.0.0.1:8000，自动重载）
- migrate [revision]     执行数据库迁移（默认 head）
- seed                    写入开发种子数据（校区 + 演示账号）
- test [pytest 参数...]   运行后端测试
"""

import argparse
import os
import runpy
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def bootstrap_database() -> str:
    """未配置数据库时回落到本地 dev.db，避免每次手动设置环境变量。"""
    current = os.environ.get("DATABASE_URL")
    if current:
        return current
    env_files = (BASE_DIR / ".env", BASE_DIR.parent / ".env")
    if any(path.exists() for path in env_files):
        # 交给 pydantic-settings 读取 .env，此处不覆盖
        return "由 .env 配置"
    dev_db = BASE_DIR / "dev.db"
    if dev_db.exists():
        # 必须在导入 app.core.config 之前写入，Settings 才会生效
        os.environ["DATABASE_URL"] = f"sqlite+pysqlite:///{dev_db.as_posix()}"
        return str(dev_db)
    return "未配置（请复制 .env.example 为 .env 或先执行 seed）"


def cmd_runserver(args: argparse.Namespace) -> None:
    import uvicorn

    host, port = args.host, args.port
    if args.addrport:
        host_part, _, port_part = args.addrport.rpartition(":")
        if not host_part or not port_part.isdigit():
            raise SystemExit("地址格式应为 host:port，例如 127.0.0.1:8000")
        host, port = host_part, int(port_part)

    database = bootstrap_database()
    print(f"[manage] 数据库：{database}")
    print(f"[manage] 接口文档：http://{host}:{port}/docs")
    uvicorn.run(
        "app.main:app",
        host=host,
        port=port,
        reload=args.reload,
        # 只监听业务代码，避免 .venv / dev.db 变化触发重启
        reload_dirs=[str(BASE_DIR / "app"), str(BASE_DIR / "alembic")]
        if args.reload
        else None,
    )


def cmd_migrate(args: argparse.Namespace) -> None:
    from alembic import command
    from alembic.config import Config

    database = bootstrap_database()
    config = Config(str(BASE_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BASE_DIR / "alembic"))
    print(f"[manage] 数据库：{database}")
    print(f"[manage] 迁移目标：{args.revision}")
    command.upgrade(config, args.revision)


def cmd_seed(_: argparse.Namespace) -> None:
    database = bootstrap_database()
    print(f"[manage] 数据库：{database}")
    runpy.run_path(str(BASE_DIR / "scripts" / "seed_dev.py"), run_name="__main__")


def cmd_test(args: argparse.Namespace) -> None:
    import pytest

    raise SystemExit(pytest.main(args.extra))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="manage.py", description="校园平台后端开发入口")
    sub = parser.add_subparsers(dest="command", required=True)

    runserver = sub.add_parser("runserver", help="启动开发服务器")
    runserver.add_argument("addrport", nargs="?", help="监听地址，例如 0.0.0.0:8000")
    runserver.add_argument("--host", default="127.0.0.1")
    runserver.add_argument("--port", type=int, default=8000)
    runserver.add_argument(
        "--reload",
        dest="reload",
        action="store_true",
        default=True,
        help="代码变更自动重载（默认开启）",
    )
    runserver.add_argument("--no-reload", dest="reload", action="store_false", help="关闭自动重载")
    runserver.set_defaults(func=cmd_runserver)

    migrate = sub.add_parser("migrate", help="执行 Alembic 迁移")
    migrate.add_argument("revision", nargs="?", default="head")
    migrate.set_defaults(func=cmd_migrate)

    seed = sub.add_parser("seed", help="写入开发种子数据")
    seed.set_defaults(func=cmd_seed)

    test = sub.add_parser("test", help="运行 pytest")
    test.add_argument("extra", nargs=argparse.REMAINDER)
    test.set_defaults(func=cmd_test)
    return parser


def main() -> None:
    # alembic 与 uvicorn 都按工作目录解析相对路径，统一切到 backend/
    os.chdir(BASE_DIR)
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    sys.exit(main())
