# 校园交易平台 —— 数据库环境搭建与连接配置说明（阶段二）

- **负责成员**：成员 11
- **数据库版本**：MySQL 8.0（InnoDB、`utf8mb4 / utf8mb4_0900_ai_ci`、UTC 时区）
- **数据库名**：`campus_trading_platform`

---

## 目录结构

```text
db/
├── docker-compose.yml            # Docker Compose 一键启动 MySQL 8.0 编排文件
├── .env.example                  # 环境变量配置模板（复制为 .env 使用）
├── .gitignore                    # 忽略本机 .env 与临时文件
├── my.cnf.example                # 本机手动安装 MySQL 8.0 时的参考配置
├── README.md                     # 本说明文档
├── init/                         # Docker 首次启动时按文件名顺序自动执行的脚本
│   ├── 01_schema.sql             # 建库建表 + 10 张表索引/外键/CHECK 约束 + 6 个初始商品分类
│   └── 02_seed.sql               # 开发与联调测试数据
├── migrations/                   # 已有旧库的增量升级脚本（禁止删卷重建已有业务库）
│   ├── 01_lost_found_images.sql          # 旧库补充失物招领图片字段（已被幂等版 05 覆盖）
│   ├── 02_create_message_tables.sql      # 创建站内私信会话表与消息表
│   ├── 03_create_message_images.sql      # 创建私信图片附件表
│   ├── 04_extend_conversation_scope.sql  # 扩展会话支持失物招领与跑腿跨业务对象
│   └── 05_sync_lost_found_image_columns.sql # 幂等同步失物招领图片字段与 CHECK 约束
└── scripts/
    ├── verify_db.sql             # 环境、时区、10 表行数、16 项约束及跑腿并发抢单 SQL 校验脚本
    ├── test_connection.py        # Python / SQLAlchemy 连库与 UTC 时区验证脚本
    ├── reset_local_mysql.sql     # 本机 MySQL 8.0 重建库及创建 campus_app 账号脚本
    └── requirements.txt          # Python 连库最小依赖清单
```

---

## 一、方式 A：Docker Compose 一键启动（推荐）

> 前提：本机已安装并启动 **Docker Desktop**（Windows / macOS）或 Docker Engine（Linux）。

### 1. 准备环境变量

在 `db/` 目录下复制模板文件：

```powershell
Copy-Item .env.example .env
```

> **端口冲突提醒**：默认映射宿主机 `3306` 端口。如果你的电脑已经安装了本机 MySQL 服务占用了 `3306`，请把 `.env` 中的 `MYSQL_PORT` 改为 `3307`。

### 2. 启动并自动初始化数据库

```powershell
docker compose up -d
```

查看启动状态（等待 `STATUS` 显示 `healthy`）：

```powershell
docker compose ps
```

首次启动时，容器会自动按顺序执行 `init/01_schema.sql` 与 `init/02_seed.sql`，并自动创建：
- 数据库：`campus_trading_platform`
- 业务专用账号：`campus_app`（密码见 `.env`，默认 `campus_dev_123456`，仅拥有 `campus_trading_platform` 库权限）

### 3. 常用运维命令

```powershell
# 查看初始化与运行日志
docker compose logs -f mysql

# 进入容器内 MySQL 命令行（以业务账号登录）
docker compose exec mysql mysql -ucampus_app -pcampus_dev_123456 campus_trading_platform

# 停止容器（保留数据）
docker compose stop

# 彻底重置数据库（删除数据卷并重新跑一遍 01_schema.sql 与 02_seed.sql）
docker compose down -v
docker compose up -d
```

---

## 二、方式 B：本机手动安装 MySQL 8.0（未装 Docker 的备选方案）

1. 确保安装 **MySQL 8.0.16 及以上版本**（不可使用 MySQL 5.7，`utf8mb4_0900_ai_ci` 排序规则与 `CHECK` 约束均依赖 8.0）。
2. 参考 [my.cnf.example](my.cnf.example) 修改本机 `my.ini` / `my.cnf`，重点确保：
   ```ini
   default-time-zone = '+00:00'
   character-set-server = utf8mb4
   collation-server = utf8mb4_0900_ai_ci
   ```
   修改后重启 MySQL 服务。
3. 使用 `root` 依次执行以下脚本：
   ```powershell
   mysql -u root -p < scripts/reset_local_mysql.sql
   mysql -u root -p < init/01_schema.sql
   mysql -u root -p < init/02_seed.sql
   ```

---

## 二（补）、已有旧库增量升级迁移（7 张表 → 10 张表）

如果本地已有初始化过的旧库（且保留了联调或测试数据），**请先备份，切勿删除数据卷重建**，按以下顺序执行增量迁移即可（`02`–`05` 均可安全重放）：

```powershell
# Docker 环境示例（在 db/ 目录下执行）
Get-Content migrations/02_create_message_tables.sql -Raw -Encoding UTF8 | docker compose exec -T mysql mysql -uroot -p<ROOT_PASSWORD> --default-character-set=utf8mb4 campus_trading_platform
Get-Content migrations/03_create_message_images.sql -Raw -Encoding UTF8 | docker compose exec -T mysql mysql -uroot -p<ROOT_PASSWORD> --default-character-set=utf8mb4 campus_trading_platform
Get-Content migrations/04_extend_conversation_scope.sql -Raw -Encoding UTF8 | docker compose exec -T mysql mysql -uroot -p<ROOT_PASSWORD> --default-character-set=utf8mb4 campus_trading_platform
Get-Content migrations/05_sync_lost_found_image_columns.sql -Raw -Encoding UTF8 | docker compose exec -T mysql mysql -uroot -p<ROOT_PASSWORD> --default-character-set=utf8mb4 campus_trading_platform
```

> 说明：`05_sync_lost_found_image_columns.sql` 会自动检测字段与 `chk_lost_found_image` 约束是否已存在，已执行过旧版 `01_lost_found_images.sql` 的库可直接运行并跳过。执行完毕后请运行下方的 `verify_db.sql` 与 `SHOW CREATE TABLE` 核对结构。

---

## 三、初始化验证

### 1. 执行 SQL 自动化校验脚本（推荐）

Docker 环境下执行：

```powershell
Get-Content scripts/verify_db.sql -Raw | docker compose exec -T mysql mysql -ucampus_app -pcampus_dev_123456 campus_trading_platform
```

该脚本会自动检查并输出：
- MySQL 版本、全局/会话时区（`+00:00`）、字符集与排序规则
- 10 张业务表行数（新库初始为 `users=5`、`product_categories=6`、`products=4`、`product_images=5`、`lost_found_items=3`、`errands=4`、`admin_audit_logs=2`、`conversations=0`、`messages=0`、`message_images=0`）
- 16 项约束（含私信防自聊、单业务互斥、唯一会话、非空消息、图片级联删除与失物图片校验）及并发抢单原子 SQL 用例全部为 `PASS`（所有测试写入均会自动回滚，不污染业务数据）

### 2. 执行 Python / SQLAlchemy 连库验证

```powershell
pip install -r scripts/requirements.txt
python scripts/test_connection.py
```

---

## 四、给成员 7（FastAPI 后端）的连接配置对接指南

### 1. 环境变量连接串

> 若本机 Docker 映射端口为 `3307`，请将下面 URL 中的 `3306` 替换为 `3307`。

- **同步（SQLAlchemy + PyMySQL）**：
  ```env
  DATABASE_URL=mysql+pymysql://campus_app:campus_dev_123456@127.0.0.1:3306/campus_trading_platform?charset=utf8mb4
  ```
- **异步（SQLAlchemy + asyncmy）**：
  ```env
  DATABASE_URL=mysql+asyncmy://campus_app:campus_dev_123456@127.0.0.1:3306/campus_trading_platform?charset=utf8mb4
  ```
- **异步（SQLAlchemy + aiomysql）**：
  ```env
  DATABASE_URL=mysql+aiomysql://campus_app:campus_dev_123456@127.0.0.1:3306/campus_trading_platform?charset=utf8mb4
  ```

> **依赖提醒**：使用 `PyMySQL` 连接 MySQL 8.0 默认的 `caching_sha2_password` 认证插件时，必须同时安装 `cryptography` 包（见 `scripts/requirements.txt`）。

### 2. 连接池强制 UTC 会话时区（必配）

除 MySQL 服务端配置 `default-time-zone = '+00:00'` 外，后端建连时需显式执行 `SET time_zone = '+00:00'`：

```python
from sqlalchemy import create_engine, event

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=1800,
)

@event.listens_for(engine, "connect")
def _set_utc_timezone(dbapi_connection, _connection_record):
    with dbapi_connection.cursor() as cursor:
        cursor.execute("SET time_zone = '+00:00'")
```

> 异步引擎（`create_async_engine`）请将监听器绑定到 `engine.sync_engine` 上：
> `@event.listens_for(async_engine.sync_engine, "connect")`。

### 3. 联调必看注意事项

1. **UTC 时间序列化**：MySQL `DATETIME(3)` 读到 Python 后是不带时区信息的 naive `datetime`（但其值本身是 UTC），在 Pydantic 响应模型中序列化时应补齐 `timezone.utc`，统一输出形如 `2026-11-20T08:00:00Z` 的 ISO 8601 字符串。
2. **测试账号密码哈希初始化**：`init/02_seed.sql` 中的 `password_hash` 为初始占位值，后端环境就绪后在 `backend/` 目录执行 `python -m scripts.init_test_passwords` 即可写入真实可用的本地联调密码哈希。
3. **健康检查接口**：`GET /health` 建议通过 `SELECT 1` 验证数据库连通性。
4. **异常处理边界**：切勿将所有 `IntegrityError` 一律映射为 `409`；仅唯一约束冲突（错误码 `1062`，如 `uk_users_username` / `uk_users_phone`）映射为 `409 ACCOUNT_CONFLICT`，外键约束（`1451/1452`）与 `CHECK` 约束（`3819`）应按业务语义区分处理。

---

## 五、预置测试账号一览

| 用户ID | 用户名 | 昵称 | 手机号 | 角色 | 状态 | 说明 |
|---:|---|---|---|---|---|---|
| 1 | `admin01` | 平台管理员 | `13800000001` | `admin` | 正常 | 后台管理测试账号 |
| 2 | `lin_stu` | 林同学 | `13800000002` | `user` | 正常 | 卖家 / 失主 / 跑腿接单人 |
| 3 | `zhou_stu` | 周同学 | `13800000003` | `user` | 正常 | 卖家 / 拾物者 / 跑腿发布者 |
| 4 | `chen_stu` | 陈同学 | `13800000004` | `user` | 正常 | 失主 / 跑腿发布与接单人 |
| 5 | `spam_usr` | 测试封禁号 | `13800000005` | `user` | 已封禁 | 校验 403 `FORBIDDEN` 拦截 |

*(在 `backend/` 目录执行 `python -m scripts.init_test_passwords` 后即可用本地测试密码登录上述账号)*
