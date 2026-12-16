# CampusTrading · 校园交易平台

面向校园场景的综合服务平台，围绕二手交易、失物招领和跑腿服务组织功能，并提供个人中心与后台管理入口。

项目采用前后端分离结构：Vue 3 前端、FastAPI 后端与 MySQL 8 数据库分别位于 `frontend/`、`backend/` 和 `db/`。

> **当前阶段：全站前后端联调就绪。** 认证登录/注册、个人资料与个人记录（我的商品/失物/跑腿/接单）、二手交易、失物招领（含图片上传）、跑腿服务以及管理后台均已接入 FastAPI 真实接口与 MySQL 持久化，可直接拉取后进行端到端联调与系统测试。

## 目录

- [功能与开发进度](#功能与开发进度)
- [技术栈与环境要求](#技术栈与环境要求)
- [项目结构](#项目结构)
- [本地快速开始](#本地快速开始)
- [配置与接口约定](#配置与接口约定)
- [开发检查](#开发检查)
- [常见问题](#常见问题)
- [模块文档](#模块文档)

## 功能与开发进度

### 业务模块

| 模块 | 已实现功能 | 前端入口 | 后端路由前缀 |
| --- | --- | --- | --- |
| 二手交易 | 商品大厅、分类检索、商品详情、发布与卖家下架 | `/products` | `/api/v1/products` |
| 失物招领 | 寻物/拾物列表、关键词与类型筛选、带图发布、编辑与完结 | `/lost-found` | `/api/v1/lost-found` |
| 跑腿服务 | 任务大厅、发布、原子接单、确认送达与确认完成 | `/errands` | `/api/v1/errands` |
| 用户与个人中心 | 真实注册/登录、JWT 会话恢复、资料修改、我的发布与我的接单 | `/login`、`/profile` | `/api/v1/auth`、`/api/v1/users/me*` |
| 后台管理 | 用户封禁/解封、三类内容违规下架/恢复/逻辑删除与操作审计 | `/admin` | `/api/v1/admin` |

### 当前实现

| 工程 | 已有内容 |
| --- | --- |
| 前端 | Vue 3 工程、前后台双布局、路由与管理员权限守卫、Pinia 登录态与 `/users/me` 会话恢复、Axios 统一鉴权与错误处理；全部 5 大模块已对接真实后端接口 |
| 后端 | 配置管理、统一响应、全局异常、日志、CORS、SQLAlchemy 共享会话与事务边界（UoW）、Argon2id + JWT 认证，以及 `auth`、`user`、`product`、`lost_found`、`errand`、`admin` 全量业务路由与单元测试/MySQL 集成测试 |
| 数据库 | MySQL 8.0 Docker Compose 编排、7 张业务表建表与约束脚本、测试种子数据、失物照片扩展迁移脚本（`db/migrations/01_lost_found_images.sql`）及 SQL 约束校验脚本 |

## 技术栈与环境要求

| 范围 | 技术与要求 |
| --- | --- |
| 前端 | JavaScript、Vue 3、Vite 8、Vue Router、Pinia、Element Plus、Axios、Lucide |
| 前端运行环境 | 建议 Node.js 24.x；当前锁定 Vite 的 Node.js 要求为 `^20.19.0 \|\| >=22.12.0`；使用 npm |
| 后端 | Python 3.12+（推荐 3.13.x）、FastAPI、Uvicorn、SQLAlchemy 2、PyMySQL、Pydantic 2、Argon2id、PyJWT |
| 后端质量检查 | Ruff、Pytest、FastAPI TestClient |
| 数据库 | MySQL 8.0+，InnoDB，`utf8mb4 / utf8mb4_0900_ai_ci`，UTC 时区 |
| 数据库运行方式 | Docker Compose；也可使用本机 MySQL 或 WSL2 MySQL |
| 版本管理 | Git / GitHub |

前端依赖以 [package.json](frontend/package.json) 和 [package-lock.json](frontend/package-lock.json) 为准；后端依赖以 [requirements.txt](backend/requirements.txt) 和 [requirements-dev.txt](backend/requirements-dev.txt) 为准。

## 项目结构

```text
CampusTrading/
├── README.md                       # 项目总览与启动入口
├── .gitignore                      # 公共忽略规则
├── docs/                           # 接口契约、认证/管理/商品与联调文档
├── frontend/                       # Vue 3 前端工程
│   ├── package.json
│   ├── vite.config.js              # 别名与开发代理
│   ├── .env.development            # 默认后端代理地址
│   ├── tests/                      # 路由重定向、接口适配与演示服务单测
│   └── src/
│       ├── api/                    # auth、user、lostFound、errand 真实接口封装
│       ├── components/             # 分页、搜索、状态标签、图片上传等公共组件
│       ├── features/profile-admin/ # 个人中心与后台管理共用组件与接口适配
│       ├── layouts/                # 前台与后台布局
│       ├── router/                 # 全站路由与访问/角色守卫
│       ├── stores/                 # Pinia 登录态与会话恢复
│       ├── styles/                 # 全局样式与暖调纸感设计令牌
│       ├── utils/                  # Axios 请求、安全回跳、金额及时间工具
│       └── views/                  # 各业务模块页面
├── backend/                        # FastAPI 后端工程
│   ├── .env.example                # 后端配置模板（含数据库与 JWT 项）
│   ├── pyproject.toml              # Ruff / Pytest 配置
│   ├── requirements*.txt           # 运行与开发依赖
│   ├── scripts/                    # 种子账号密码初始化等运维脚本
│   ├── app/
│   │   ├── main.py                 # 应用入口与健康检查
│   │   ├── api/v1/                 # 全量业务路由聚合入口
│   │   ├── core/                   # 配置、JWT/密码安全、共享依赖、响应、异常、日志、CORS
│   │   ├── db/                     # 共享 Base、Engine、Session 与 UoW
│   │   └── modules/                # auth、user、product、lost_found、errand、admin 模块
│   └── tests/                      # 后端单元与 MySQL 集成测试
└── db/                             # 数据库环境与脚本
    ├── docker-compose.yml          # MySQL 容器编排
    ├── .env.example                # 端口、账号与密码模板
    ├── init/                       # 建表与测试数据初始化
    ├── migrations/                 # 增量表结构迁移脚本（失物照片字段等）
    └── scripts/                    # SQL 校验、本机重置及 Python 连库验证
```

## 本地快速开始

完整联调推荐按 **数据库 → 后端 → 前端** 的顺序启动，以下每一步均从仓库根目录开始。

### 1. 获取项目

```bash
git clone https://github.com/ZorraXiao/CampusTrading.git
cd CampusTrading
```

### 2. 启动并初始化数据库

**方式 A：Docker Compose（推荐）**

Windows / PowerShell：

```powershell
cd db
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up -d
docker compose ps
```

Linux / macOS：

```bash
cd db
test -f .env || cp .env.example .env
docker compose up -d
docker compose ps
```

首次创建空数据卷时，MySQL 会依次执行 `01_schema.sql` 与 `02_seed.sql`，建立以下 7 张表并写入测试数据：

| 数据表 | 用途 |
| --- | --- |
| `users` | 用户与角色 |
| `product_categories` | 商品分类 |
| `products` | 二手商品 |
| `product_images` | 商品图片 |
| `lost_found_items` | 寻物与拾物信息 |
| `errands` | 跑腿任务 |
| `admin_audit_logs` | 管理员操作日志 |

新库按顺序导入 `init/01_schema.sql` 和 `init/02_seed.sql` 即可，建表时已经包含失物照片字段及约束。手动导入方式见[数据库文档](db/README.md)。

**仅升级旧库时执行一次迁移。** 先备份并检查 `lost_found_items` 表。仅当 `image_content_type` 和 `image_data` 均不存在时，在 `db/` 目录执行以下命令。若只缺一列，请先核对表结构。

```powershell
docker compose cp migrations/01_lost_found_images.sql mysql:/tmp/01_lost_found_images.sql
docker compose exec mysql mysql -uroot -p -e "SOURCE /tmp/01_lost_found_images.sql"
```


### 3. 配置并启动后端

Windows / PowerShell（在 `backend/` 目录下执行）：

```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

编辑 `backend/.env`，填写本机数据库连接串 `DATABASE_URL` 与随机生成的 `JWT_SECRET_KEY`（可用 `.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"` 生成）。默认 Docker 数据库连接串为：

```dotenv
DATABASE_URL=mysql+pymysql://campus_app:campus_dev_123456@127.0.0.1:3306/campus_trading_platform?charset=utf8mb4
```

**初始化种子测试账号密码**（`02_seed.sql` 默认密码哈希为占位值，初始化后方可用于登录）：

```powershell
.\.venv\Scripts\python.exe -m scripts.init_test_passwords
```

按提示输入 8–64 位测试密码即可同时为 5 个预置账号设置密码：

| 用户名 | 昵称 | 角色 | 状态 |
| --- | --- | --- | --- |
| `admin01` | 平台管理员 | `admin` | 启用 |
| `lin_stu` | 林同学 | `user` | 启用 |
| `zhou_stu` | 周同学 | `user` | 启用 |
| `chen_stu` | 陈同学 | `user` | 启用 |
| `spam_usr` | 测试封禁号 | `user` | 已封禁（用于校验 403 拦截） |

启动后端开发服务：

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Linux / macOS 将 `.venv\Scripts\python.exe` 替换为 `.venv/bin/python`。

| 入口 | 默认地址 |
| --- | --- |
| 健康检查 | [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health) |
| Swagger UI | [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) |
| OpenAPI 定义 | [http://127.0.0.1:8000/openapi.json](http://127.0.0.1:8000/openapi.json) |

### 4. 启动前端

```bash
cd frontend
npm ci
npm run dev
```

默认访问 [http://localhost:5173](http://localhost:5173)。前端开发服务器会自动将 `/api` 与 `/health` 请求代理到 `http://127.0.0.1:8000`。

## 配置与接口约定

### 配置入口

| 工程 | 配置文件 | 主要配置 |
| --- | --- | --- |
| 前端 | `frontend/.env.development`；本地覆盖可用 `frontend/.env.local` | `VITE_API_BASE_URL`：Vite 开发代理的后端目标地址；可选 `VITE_PROFILE_ADMIN_MOCK=true` 开启纯前端演示入口 |
| 后端 | 从 `backend/.env.example` 复制的 `backend/.env` | 应用环境、API 前缀、日志级别、CORS 来源、`DATABASE_URL`、`JWT_SECRET_KEY` |
| 数据库 | 从 `db/.env.example` 复制的 `db/.env` | MySQL 监听地址、映射端口、数据库名和账号密码 |

后端 `.env` 启用了 `extra="forbid"`，仅可填写 `backend/.env.example` 中声明的配置项；`HOST` / `PORT` 以 Uvicorn CLI 启动参数为准。CORS 默认允许 `localhost:5173` 和 `127.0.0.1:5173`。

### 联调数据约定

- 业务接口前缀为 `/api/v1`；健康检查单独使用 `/health`。
- 统一业务响应结构为 `{ "code": "SUCCESS", "message": "ok", "data": ... }`。
- 受保护接口统一使用 `Authorization: Bearer <access_token>`。
- JSON 字段使用 `snake_case`；对外业务 ID 按十进制字符串处理。
- 商品价格和跑腿费用以整数分传输，对应 `price_cents`、`fee_cents`（商品接口同时兼容元字符串）。
- 时间按 UTC 处理，接口时间字段使用 ISO 8601，例如 `2026-11-20T08:00:00Z`。

## 开发检查

前端单测与生产构建（在 `frontend/` 中执行）：

```bash
npm test
npm run build
```

后端代码检查与测试（在 `backend/` 中执行，PowerShell）：

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest -q
```

如需运行真实 MySQL 集成测试（仅限本地开发库，测试事务自动回滚）：

```powershell
$env:RUN_MYSQL_INTEGRATION = "1"
.\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:RUN_MYSQL_INTEGRATION
```

## 常见问题

**前端提示 Node.js 版本不兼容？** 以锁文件中 Vite 的 `engines.node` 为准。当前要求 `^20.19.0 || >=22.12.0`，Node.js 18 不满足要求。

**MySQL 无法启动，提示 3306 端口占用？** 将 `db/.env` 的 `MYSQL_PORT` 改为 `3307` 等空闲端口并同步修改 `backend/.env` 的 `DATABASE_URL` 端口。

**预置账号（如 `admin01`、`lin_stu`）登录提示用户名或密码错误？** `db/init/02_seed.sql` 写入的是占位密码哈希，请在 `backend/` 执行 `python -m scripts.init_test_passwords` 初始化本地测试密码。

**失物招领列表或带图发布报 500 数据库列不存在？** 请确认已对 `campus_trading_platform` 库执行增量迁移脚本 `db/migrations/01_lost_found_images.sql`。

**后端启动报配置校验错误？** 检查 `backend/.env` 中 `DATABASE_URL` 和 `JWT_SECRET_KEY` 是否已配置且无拼写错误的未知字段。

## 模块文档

- [前端开发指南](frontend/README.md)：页面结构、公共组件、接口封装与视觉规范。
- [后端开发指南](backend/README.md)：配置、统一响应、共享数据库/认证依赖、模块分层与测试。
- [数据库开发指南](db/README.md)：Docker / 本机 MySQL、初始化、连接验证与测试数据。
- [统一认证与资料契约](docs/auth-api.md)：注册、登录、`/users/me` 与共享身份依赖。
- [管理后台接口契约](docs/admin-api.md)：用户封禁/解封、内容治理与操作审计。
- [失物招领 & 跑腿接口契约](docs/api-contract.md)：字段、状态流转、权限与错误码约定。
