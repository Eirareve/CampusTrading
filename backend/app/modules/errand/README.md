# 跑腿服务后端模块（Errand）

> 负责成员：成员10
>
> 当前阶段：阶段四前后端联调与问题修复
>
> 技术栈：FastAPI + SQLAlchemy 2 + PyMySQL + MySQL 8.0

本模块实现跑腿任务发布、大厅查询、详情、接单、确认送达、确认完成，以及个人中心的发布和接单记录。当前已接入主应用、统一 JWT 认证、共享数据库会话和共享用户模型。

## 1. 业务规则与状态流转

| 前置状态 | 操作者 | 动作 | 成功后状态 | 写入时间 |
|---|---|---|---|---|
| `pending` | 非发布者的已登录用户 | 接单 | `in_progress` | `accepted_at` |
| `in_progress` | 接单人 | 确认送达 | `pending_confirm` | `delivered_at` |
| `pending_confirm` | 发布者 | 确认完成 | `completed` | `completed_at` |

- 接单使用带状态、接单人和发布者条件的原子 `UPDATE`，并发时仅一人成功，其余返回 `409 ERRAND_ALREADY_ACCEPTED`。
- 禁止自接单，由服务层和数据库 `chk_errands_no_self_accept` 共同约束；接口返回 `409 SELF_ACCEPT_NOT_ALLOWED`。
- 接单人不能代替发布者确认完成，发布者不能跳过送达直接完成。
- 大厅默认展示全部未删除、未违规下架的任务，并支持按 `pending`、`in_progress`、`pending_confirm`、`completed` 四种状态筛选。
- 逻辑删除或违规下架的任务不出现在公开大厅和公开详情中。
- 联系方式仅发布者、接单人可见；访客和其他用户得到 `null`；已完成或违规下架任务对所有角色隐藏。
- 金额使用整数分，外部 ID 使用字符串，时间使用 UTC ISO 8601 并以 `Z` 结尾。

## 2. 当前目录与公共依赖

```text
backend/app/modules/errand/
├── __init__.py
├── README.md
├── requirements.txt     # 跑腿直接依赖说明；实际安装以公共依赖清单为准
├── models.py            # errands ORM，复用共享 Base 和 User
├── schemas.py           # 请求、响应、分页与个人中心 Schema
├── repository.py        # 查询、分页和原子状态更新
├── service.py           # 状态流转、权限、隐私与响应组装
└── router.py            # 大厅/操作路由与个人中心路由
```

测试位于 `backend/tests/test_errand_api.py`。

模块使用的公共能力：

- `app.core.dependencies.CurrentUser`：要求有效 JWT 且账号未封禁。
- `app.core.dependencies.OptionalUser`：允许访客访问，但拒绝无效令牌和封禁账号。
- `app.core.dependencies.SessionDep`：每请求独立的共享数据库会话。
- `app.db.base.Base`、`app.modules.auth.model.User`：共享 ORM 基类和用户模型。
- `app.core.response.success_response`：统一响应结构。

早期模块内的 `database.py`、`dependencies.py` 已删除，不应恢复。

## 3. 接口清单

统一前缀为 `/api/v1`，响应结构为：

```json
{
  "code": "SUCCESS",
  "message": "ok",
  "data": {}
}
```

| 方法 | 路径 | 认证 | 成功状态 | 说明 |
|---|---|---|---|---|
| GET | `/api/v1/errands` | 否 | 200 | 任务大厅 |
| POST | `/api/v1/errands` | 是 | 201 | 发布任务 |
| GET | `/api/v1/errands/{errand_id}` | 可选 | 200 | 公开详情 |
| POST | `/api/v1/errands/{errand_id}/accept` | 是 | 200 | 接单 |
| POST | `/api/v1/errands/{errand_id}/deliver` | 是 | 200 | 确认送达 |
| POST | `/api/v1/errands/{errand_id}/complete` | 是 | 200 | 确认完成 |
| GET | `/api/v1/users/me/errands` | 是 | 200 | 个人中心跑腿列表 |
| GET | `/api/v1/users/me/errands/{errand_id}` | 是 | 200 | 个人中心跑腿详情 |

路由已在 `app/api/v1/router.py` 注册，无需其他成员再次接入。个人列表统一使用 `/users/me/errands`，不再保留 `/errands/mine`、`/errands/accepted` 旧接口。

### 3.1 任务大厅

`GET /api/v1/errands` 支持：

| 参数 | 默认值 | 约束 |
|---|---|---|
| `page` | 1 | 大于等于 1 |
| `page_size` | 10 | 1–100 |
| `keyword` | 空 | 最长 100，匹配起点、终点、物品说明 |
| `status` | 空 | `pending`、`in_progress`、`pending_confirm`、`completed` |
| `sort` | `created_at` | `created_at`、`id` |
| `order` | `desc` | `asc`、`desc` |

大厅默认返回四种状态的全部正常任务；已完成任务仍可被筛出，但详情中的联系方式对所有角色隐藏。大厅列表不返回联系方式。

列表项字段：`id`、`publisher_id`、`publisher_nickname`、`accepter_id`、`accepter_nickname`、`publisher`、`accepter`、`start_location`、`end_location`、`fee_cents`、`item_desc`、`status`、`accepted_at`、`delivered_at`、`completed_at`、`created_at`、`updated_at`。详情在这些字段基础上额外返回 `contact_info`；`image_url` 暂不支持。

### 3.2 发布任务

请求体拒绝额外字段：

| 字段 | 必填 | 约束 |
|---|---|---|
| `start_location` | 是 | 1–100 字符，自动去首尾空白 |
| `end_location` | 是 | 1–100 字符 |
| `fee_cents` | 是 | 大于 0，小于等于 10,000,000 |
| `item_desc` | 是 | 1–1000 字符 |
| `contact_info` | 否 | 1–100 字符；省略时使用当前用户手机号快照 |

当前数据库和接口没有跑腿图片字段，前端不应提交 `image_url`。

### 3.3 个人中心跑腿记录

`GET /users/me/errands` 支持：

- `participation=published`：我发布的任务，默认值。
- `participation=accepted`：我接取的任务。
- `status`：四种业务状态之一。
- `keyword`：起点、终点或物品说明关键词。
- `page`、`page_size`：分页参数。

个人记录会保留违规下架状态和下架原因，但联系方式仍按隐私规则隐藏。个人详情仅发布者或接单人可访问，其他用户返回 `403 FORBIDDEN`。

## 4. JWT 身份认证

受保护接口使用统一 Bearer 令牌：

```http
Authorization: Bearer <access_token>
```

- 未登录、令牌无效或过期：`401 UNAUTHENTICATED`。
- 账号封禁：`403 FORBIDDEN`。
- 公开大厅无需令牌；公开详情可带令牌以计算联系方式可见性。
- `X-User-Id` 不再是有效身份来源，不能用于绕过认证。

令牌签发、校验和用户状态检查由成员7维护的公共认证模块负责。

## 5. 原子更新与响应一致性

接单、送达、完成均在 `repository.py` 中执行条件原子更新，并在 Service 中检查受影响行数。抢单核心条件为：

```sql
UPDATE errands
SET accepter_id = :uid, status = 'in_progress', accepted_at = :now
WHERE id = :id
  AND is_deleted = 0
  AND moderation_status = 'normal'
  AND status = 'pending'
  AND accepter_id IS NULL
  AND publisher_id <> :uid;
```

共享 Session 使用 `expire_on_commit=False`。原子更新提交后必须调用 `db.expire_all()` 再查询响应数据，避免 `accepter` 等已缓存关系返回旧值。测试 Session 使用相同配置，以覆盖该生产行为。

## 6. 错误码

| HTTP | code | 场景 |
|---|---|---|
| 401 | `UNAUTHENTICATED` | 未登录、令牌无效或过期 |
| 403 | `FORBIDDEN` | 封禁、越权送达/完成、查看他人个人详情 |
| 404 | `ERRAND_NOT_FOUND` | 任务不存在、已删除或公开访问已下架任务 |
| 409 | `ERRAND_ALREADY_ACCEPTED` | 任务已被其他同学接取 |
| 409 | `SELF_ACCEPT_NOT_ALLOWED` | 不能接取自己发布的任务 |
| 409 | `INVALID_STATE_TRANSITION` | 当前状态不允许目标操作 |
| 422 | `VALIDATION_ERROR` | 参数类型、长度、枚举或额外字段不合法 |

## 7. 数据库、配置与启动

本模块复用已有数据库脚本，不新增或修改 SQL：

- `db/init/01_schema.sql`：`errands` 表、索引、外键和 CHECK 约束。
- `db/init/02_seed.sql`：跑腿测试数据。
- `db/scripts/verify_db.sql`：数据库约束与抢单校验。

ORM 映射见 `models.py`，用户模型来自公共认证模块。实际运行依赖统一安装：

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

数据库和 JWT 配置放在 `backend/.env`，模板见 `backend/.env.example`。完整数据库、后端、前端启动顺序和测试账号初始化见仓库根目录 `README.md`，本模块不维护独立启动入口。

## 8. 测试与联调验收

```powershell
cd backend

# 跑腿测试
.\.venv\Scripts\python.exe -m pytest tests/test_errand_api.py -q

# 全量后端测试
.\.venv\Scripts\python.exe -m pytest -q

# 跑腿代码检查
.\.venv\Scripts\python.exe -m ruff check app/modules/errand tests/test_errand_api.py
.\.venv\Scripts\python.exe -m ruff format --check app/modules/errand tests/test_errand_api.py
```

自动化测试覆盖大厅四种状态筛选、字段校验、JWT 权限、封禁账号、联系方式、发布、重复/自接单、送达、完成、个人记录、分页和主应用路由挂载。单元测试使用内存 SQLite；真实 MySQL/JWT 验收还应验证：

1. 注册或登录后携带 Bearer 令牌访问接口。
2. 发布者发布任务，其他用户接单并送达，发布者确认完成。
3. 两个用户同时接同一任务，结果必须为一个 200、一个 409。
4. 动作响应中的状态、接单人、时间字段与 MySQL 实际记录一致。
5. 前端任务大厅、详情、发布和个人中心页面与真实接口一致。

前端跑腿 API 封装位于 `frontend/src/api/errand.js`，响应适配位于 `frontend/src/api/errand-adapter.js`。前端大厅筛选可提交 `pending`、`in_progress`、`pending_confirm`、`completed`。

## 9. 分工边界

- 成员10：跑腿用户侧后端、业务规则、后端测试和联调修复。
- 成员5：跑腿前端页面和前端接口调用。
- 成员7：公共认证、数据库访问层、路由聚合、个人中心公共契约及管理后台。
- 成员11：数据库环境、测试账号、系统测试和部署。

管理员的跑腿下架、恢复和删除由管理后台模块实现，不属于本模块的用户侧接口。
