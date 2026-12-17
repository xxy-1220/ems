# AGENTS.md · 项目规范

校园失物招领与二手交易平台。本文件是阶段 4 产物，是所有编码任务的硬约束。上游基线：PRD v1.1（已冻结）、界面与原型 v1.0（U-01～U-06 已确认）、架构与工程设计 v1.0（ADR-001～ADR-008）。

## 1. 技术栈

| 层 | 选型 |
| --- | --- |
| 前端 | Vue 3 + Vite + TypeScript + Pinia + Vue Router；用户端移动 H5；管理端 `/admin` 独立布局，Element Plus |
| 后端 | FastAPI + SQLAlchemy 2.0（`Mapped` 声明式）+ Alembic + Pydantic v2 |
| 数据库 | MySQL 8，`utf8mb4_general_ci` |
| 认证 | JWT：access 2h / refresh 7d，RBAC（user / admin） |
| 密码 | bcrypt（cost 12），不引入 passlib |
| 存储 | 适配器模式，`local` / `s3` 二选一 |
| 定时任务 | APScheduler，随应用启动 |
| 测试 | pytest + httpx；端到端 Playwright |
| 部署 | Docker Compose + Nginx |

## 2. 目录结构

```
program5/
├── AGENTS.md               本文件
├── README.md               启动与运维说明
├── docker-compose.yml      nginx + backend + mysql
├── .env.example            环境变量模板
├── backend/
│   ├── app/
│   │   ├── main.py         应用入口（中间件、异常处理、路由装配）
│   │   ├── core/           配置、统一响应、错误码、安全、依赖
│   │   ├── db/             Base、会话、依赖
│   │   ├── models/         ORM 模型（表名与 DB-01～DB-16 对齐）
│   │   ├── schemas/        Pydantic 请求/响应模型
│   │   ├── services/       业务规则与状态机（不含 HTTP 细节）
│   │   └── api/            路由层，按 API-xxx 编号分组
│   ├── alembic/            迁移脚本
│   └── tests/              pytest
└── frontend/
    ├── src/
    │   ├── api/            接口封装，只此一处写请求
    │   ├── views/          页面（PG-01～PG-17）
    │   ├── components/     复用组件
    │   ├── stores/         Pinia
    │   ├── router/         路由与守卫
    │   └── styles/         设计变量与全局样式
    └── vite.config.ts
```

## 3. 构建与运行

后端（在 `backend/` 下）：

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

前端（在 `frontend/` 下）：

```powershell
npm install
npm run dev      # 5173，/api 代理到 8000
npm run build    # 产物 dist/
```

迁移（在 `backend/` 下）：`alembic upgrade head`；新增迁移必须 `alembic revision --autogenerate -m "..."` 后人工复核，禁止直接改历史迁移。

## 4. 测试

- 后端：`backend/` 下 `python -m pytest -q`，必须全绿才算完成。
- 前端：`frontend/` 下 `npm run build` 必须无 TS 报错；涉及页面交互时用 Playwright 冒烟。
- 新增业务规则必须补用例，状态机（认领、出价、订单）单测覆盖目标 ≥ 70%。
- 测试不得依赖本机 MySQL：单元测试用 SQLite 或纯函数，接口测试用依赖覆盖。

## 5. 代码风格

- Python：PEP 8，4 空格，行宽 ≤ 120，类型注解必写；命名 `snake_case`；异常区分 `BizError`（业务）与未捕获异常（500）。
- TypeScript：严格模式，字符串单引号，2 空格，组件文件名 `PascalCase`，组合式 API + `<script setup lang="ts">`。
- 提交信息：`<模块>: <动作>`，如 `item: 新增发布接口`。
- 注释只解释「为什么」，不复述代码。

## 6. 接口约定（不可协商）

- 统一响应体：`{ code, message, data, trace_id }`；`code=0` 表示成功，HTTP 状态码同时正确。
- 错误码固定集合：`0 / 40001 / 40101 / 40102 / 40301 / 40302 / 40401 / 40901 / 40902 / 42201 / 42901 / 50000`，不得自造。
- 路由前缀 `/api/v1`，资源名用复数名词，接口编号（API-AUTH-01 等）写在路由注释里，与架构文档一致。
- 分页统一 `page` + `page_size`（默认 20，上限 100），响应 `{ items, total, page, page_size }`。
- 时间统一 UTC 存储、ISO 8601 输出带 `Z`；前端负责本地化。
- 手机号等敏感字段默认脱敏（`138****8000`），仅在认领通过或订单成交后对交易对方可见。

## 7. 数据与并发约定

- 所有表含 `id`（BIGINT 自增）、`created_at`、`updated_at`；业务可改表再加 `version` 与状态字段。
- 状态流转一律「状态白名单校验 + 乐观锁条件更新」：`UPDATE ... WHERE id=? AND status=? AND version=?`；影响行数为 0 即返回 `40901`，禁止先查后改。
- 「同一物品仅一条待审批认领」「同一物品仅一条有效预订」由生成列 + 唯一索引兜底，业务代码不得省略该索引。
- 金额用 `DECIMAL(10,2)`，禁止 float；金额比较与出价排序按 `price DESC, created_at ASC`。
- 软删除用 `status` 或 `deleted_at`，禁止物理删除历史订单、出价与审计记录。

## 8. 禁止事项

- 禁止绕过统一响应封装直接 `return dict`。
- 禁止在路由层写业务规则或直接拼 SQL；业务逻辑放 `services/`。
- 禁止把密钥、数据库口令写进代码或提交 `.env`。
- 禁止在无迁移的情况下改表结构；禁止改已发布的迁移文件。
- 禁止引入架构文档外的依赖（如需新增，先补 ADR 并获确认）。
- 禁止一次性提交多个未验证模块；每个模块自测通过后才进入下一个。
- 禁止改动已冻结的需求与界面基线（PRD v1.1、界面 v1.0 的页面与编号）。

## 9. 自检门槛（每个模块交付前）

1. `python -m pytest -q` 全绿；新增规则有用例。
2. `npm run build` 无 TS 报错；改动页面对应原型走通主流程。
3. 新增接口：统一响应、错误码、鉴权、分页、脱敏逐项核对。
4. 涉及状态变更：验证冲突路径返回 `40901`，且重复提交不产生脏数据。
5. 交付说明写清：改了哪些文件、接口与表的变化、如何验证、遗留风险。
