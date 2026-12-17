# 校园失物招领与二手交易平台

面向校园的失物招领与二手交易系统。用户端为移动 H5，管理端为独立后台（`/admin`）。

当前进度：阶段 4（项目规范）+ 阶段 5 进行中。已完成 auth 模块（API-AUTH-01～03），其余模块按 user → item/file → search → claim → bid/order → report/admin → stat 顺序开发。

上游基线文档：PRD v1.1（已冻结）、界面与原型 v1.0（已确认）、架构与工程设计 v1.0（已确认）。编码约束见 [AGENTS.md](AGENTS.md)。

## 技术栈

- 前端：Vue 3 + Vite + TypeScript + Pinia + Vue Router；管理端 Element Plus
- 后端：FastAPI + SQLAlchemy 2 + Alembic + Pydantic v2
- 数据库：MySQL 8（utf8mb4）
- 认证：JWT（access 2h / refresh 7d）+ RBAC，bcrypt 存储密码
- 部署：Docker Compose（nginx + backend + mysql）

## 目录

```
backend/    FastAPI 应用、模型、迁移、测试
frontend/   Vue 3 应用（用户端 H5 + 管理端）
docker-compose.yml
.env.example
AGENTS.md   项目规范（构建、风格、禁止事项、自检门槛）
```

## 本地运行

### 1. 数据库

准备 MySQL 8 并创建库与账号（默认 `campus_trade` / `campus`）：

```sql
CREATE DATABASE campus_trade DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
CREATE USER 'campus'@'%' IDENTIFIED BY 'campus';
GRANT ALL PRIVILEGES ON campus_trade.* TO 'campus'@'%';
```

复制 `.env.example` 为 `.env` 并按需修改（`JWT_SECRET` 生产必须替换）。

### 2. 后端

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python manage.py migrate
.\.venv\Scripts\python manage.py runserver
```

`manage.py` 提供四个子命令：

| 命令 | 说明 |
| --- | --- |
| `python manage.py runserver` | 启动开发服务器，默认 `127.0.0.1:8000`，自动重载；可指定地址 `runserver 0.0.0.0:8000`，或加 `--no-reload` |
| `python manage.py migrate` | 执行 Alembic 迁移，默认 `head` |
| `python manage.py seed` | 写入校区与演示账号 |
| `python manage.py test` | 运行 pytest |

未设置 `DATABASE_URL` 且没有 `.env` 时，`manage.py` 会自动使用 `backend\dev.db`（SQLite），无需额外配置。

- 健康检查：`GET http://127.0.0.1:8000/healthz` → `{"code":0,"message":"ok","data":{"status":"ok",...},"trace_id":"..."}`
- 接口文档（非 prod）：`http://127.0.0.1:8000/docs`

### 2.1 初始账号（开发用）

```powershell
.\.venv\Scripts\python manage.py migrate
.\.venv\Scripts\python manage.py seed
```

`seed_dev.py` 创建校区与三个账号，初始密码为学号后 6 位，首次登录强制改密：

| 学号 | 初始密码 | 角色 |
| --- | --- | --- |
| 90000001 | 000001 | ADMIN（管理端） |
| 20230001 | 230001 | USER |
| 20230002 | 230002 | USER |

本机没有 MySQL 时直接用 SQLite 临时库联调（`manage.py` 会自动识别 `dev.db`）：

```powershell
.\.venv\Scripts\python manage.py seed
.\.venv\Scripts\python manage.py runserver
```

### 3. 前端

```powershell
cd frontend
npm install
npm run dev     # http://localhost:5173 ，/api 代理到 127.0.0.1:8000
```

用户端入口 `/home`，管理端入口 `/admin`。

### 3.1 单端口部署（后端托管前端）

只想开一个端口时，先构建前端，再由 FastAPI 托管 `frontend/dist`：

```powershell
cd frontend
npm run build
cd ..\backend
.\.venv\Scripts\python manage.py runserver
```

打开 http://127.0.0.1:8000 即为完整界面（管理端 `/admin`），无需再启动 5173。
`dist` 不存在时后端自动跳过 SPA 托管，只提供 API；前端代码改动后需重新 `npm run build`。
SPA 深链接（如 `/items/4`、`/admin/stats`）由后端回退到 `index.html`，直接刷新不会 404。

## 测试与检查

```powershell
cd backend; .\.venv\Scripts\python -m pytest -q   # 后端用例必须全绿
cd frontend; npm run build                        # 类型检查 + 构建，必须无报错
```

## Docker 部署

```powershell
Copy-Item .env.example .env
docker compose up -d --build     # 前端 8080，后端 8000，MySQL 3306
```

`backend` 容器启动时先执行 `alembic upgrade head` 再拉起 uvicorn；`frontend` 由 nginx 托管并反代 `/api` 与 `/uploads`。

> 说明：本机未安装 Docker，`docker-compose.yml`、两个 Dockerfile 与 `frontend/nginx.conf` 按架构文档编写但尚未在本机实测；首次部署需确认镜像拉取与健康检查参数。

## 接口与数据约定（摘要）

- 统一响应 `{ code, message, data, trace_id }`，`code=0` 为成功；错误码固定集合 `0/40001/40101/40102/40301/40302/40401/40901/40902/42201/42901/50000`。
- 每个请求返回 `X-Trace-Id` 响应头，响应体 `trace_id` 与之一致；上游传入则复用。
- 分页 `page` + `page_size`（默认 20，上限 100），响应 `{ items, total, page, page_size }`。
- 状态流转一律「状态白名单 + 乐观锁条件更新」（`WHERE id=? AND status=? AND version=?`），影响行数为 0 返回 `40901`。
- 手机号默认脱敏，仅在认领通过或订单成交后对交易对方可见。

## 已完成 / 待办

- [x] 后端骨架：配置、统一响应与错误码、trace_id、健康检查、DB 基类与会话、Alembic 迁移、pytest 用例
- [x] 前端骨架：Vite + Vue 3 + TS、路由与布局（用户端底部 Tab / 管理端侧边栏）、设计变量、接口封装、Pinia 状态
- [x] 工程化：AGENTS.md、.env.example、docker-compose、Dockerfile、nginx 配置
- [x] auth 模块：登录（学号+密码）、首次强制改密、refresh、失败锁定与限流、改密后旧令牌失效、登录页与改密页
- [x] user 模块：API-USER-01 资料查看与更新、API-META-01 字典、资料编辑页
- [ ] item/file 模块（API-ITEM-01 起）按序开发

## auth 模块要点

| 接口 | 路径 | 说明 |
| --- | --- | --- |
| API-AUTH-01 | `POST /api/v1/auth/login` | 返回 access_token、refresh_token、must_change_pwd、user；账号不存在与密码错误统一 40101 |
| API-AUTH-02 | `POST /api/v1/auth/change-password` | 需登录；校验原密码与新密码规则，成功后 `must_change_pwd=false` |
| API-AUTH-03 | `POST /api/v1/auth/refresh` | 用 refresh_token 换新 access_token |
| API-AUTH-04 | — | v1.1 起不开放：找回密码改为由管理员重置为初始密码并强制改密（API-ADMIN-03） |

- access 2h / refresh 7d，两个令牌使用不同密钥；令牌带 `pv`（密码密文摘要），改密后旧令牌立即失效。
- 连续 5 次密码错误锁定 10 分钟；登录接口 5 次/分钟限流，均返回 42901。
- 未改密的账号访问其它受保护接口返回 40301；封禁账号可登录查看历史，写操作由 `require_writer` 返回 40302。
- 登录风控为进程内实现（`app/core/ratelimit.py`），多实例部署需换成 Redis。

## user 模块要点

| 接口 | 路径 | 说明 |
| --- | --- | --- |
| API-USER-01 | `GET /api/v1/users/me` | 返回本人资料，手机号只给 `****尾号` |
| API-USER-01 | `PATCH /api/v1/users/me` | 更新昵称、头像、学院、年级、校区、手机号；只改传入字段 |
| API-META-01 | `GET /api/v1/meta/dictionaries` | 校区与分类选项，公开接口（v1.2 补充，发布页复用） |

- 昵称：2—16 字，仅中英文、数字与下划线，不得等于学号或本人手机号。
- 手机号：11 位格式校验；**修改必须带当前密码**（无短信网关，用密码做二次验证）；已被他人绑定返回 40902。
- 校区：必须是启用的校区字典项，否则 40001；学院暂为文本（学院字典待管理端维护）。
- 头像：只接受 `/uploads/...` 或 http(s) 地址，上传能力随文件模块接入。
- 前端 [ProfileEditView.vue](frontend/src/views/ProfileEditView.vue) 在保存后同步 Pinia 中的资料，「我的」页进入时也会拉一次最新资料。
