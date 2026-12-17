"""开发用初始数据：校区、管理员与学生账号。

初始密码规则与 PRD 一致：学号后 6 位；账号首次登录强制改密。
本地无 MySQL 时可用 SQLite 临时库：DATABASE_URL=sqlite+pysqlite:///./dev.db
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.crypto import encrypt_phone, phone_tail  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.models import Campus, Category, User, UserRole  # noqa: E402

CAMPUSES = ["主校区", "东校区"]

# 分类 scope：lost（失物/招领）、trade（二手）、both（通用），发布表单按类型过滤
CATEGORIES = [
    ("校园卡", "lost"),
    ("证件", "lost"),
    ("钥匙", "lost"),
    ("数码电子", "trade"),
    ("图书教材", "trade"),
    ("生活用品", "trade"),
    ("其他", "both"),
]

USERS = [
    {"student_no": "90000001", "nickname": "审核员", "college": "信息中心", "grade": "教职工", "role": UserRole.ADMIN},
    {"student_no": "20230001", "nickname": "张同学", "college": "计算机学院", "grade": "2023", "role": UserRole.USER},
    {"student_no": "20230002", "nickname": "李同学", "college": "外国语学院", "grade": "2023", "role": UserRole.USER},
]


def main() -> None:
    settings = get_settings()
    if settings.database_url.startswith("sqlite"):
        # 仅本地临时方案；正式环境由 alembic 建表
        Base.metadata.create_all(engine)

    with SessionLocal() as session:
        for index, name in enumerate(CAMPUSES, start=1):
            if session.scalar(select(Campus).where(Campus.name == name)) is None:
                session.add(Campus(name=name, sort_order=index))

        for index, (name, scope) in enumerate(CATEGORIES, start=1):
            if session.scalar(select(Category).where(Category.name == name)) is None:
                session.add(Category(name=name, scope=scope, sort_order=index))

        for item in USERS:
            exists = session.scalar(select(User).where(User.student_no == item["student_no"]))
            if exists is not None:
                continue
            phone = f"138{int(item['student_no'][-8:]):08d}"
            session.add(
                User(
                    student_no=item["student_no"],
                    password_hash=hash_password(item["student_no"][-6:]),
                    must_change_pwd=True,
                    nickname=item["nickname"],
                    college=item["college"],
                    grade=item["grade"],
                    campus_id=1,
                    phone=encrypt_phone(phone),
                    phone_tail=phone_tail(phone),
                    role=item["role"],
                )
            )
        session.commit()

    print("初始数据就绪：")
    for item in USERS:
        print(f"  学号 {item['student_no']} / 初始密码 {item['student_no'][-6:]} / 角色 {item['role'].value}")


if __name__ == "__main__":
    main()
