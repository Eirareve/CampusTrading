# 跨业务站内私信 REST 接口

前缀：`/api/v1/messages`。所有接口要求 Bearer access token，使用统一
`{code,message,data}` 响应。ID 一律为十进制字符串，时间为 ISO 8601 UTC。

| Method | Path | Body / query |
| --- | --- | --- |
| POST | /conversations | `{"product_id":"10"}`；幂等创建或取得会话，200 |
| GET | /conversations | page=1&page_size=20，按最近活动降序 |
| GET | /conversations/{id} | 本人会话摘要 |
| GET | /conversations/{id}/messages | page=1&page_size=20，可选 before_id |
| POST | /conversations/{id}/messages | `{"content":"你好"}`，201 |
| PATCH | /conversations/{id}/read | `{"through_message_id":"31"}` |
| GET | /unread-count | 全部会话未读数 |

会话摘要包含 id、product_id、buyer_id、seller_id、product_title、
product_status、peer_id、peer_nickname、peer_avatar_url、peer_is_active、
last_message_preview、unread_count、created_at、updated_at。无历史消息时预览为 null。
不返回用户手机号、密码或商品 contact_info。

消息包含 id、conversation_id、sender_id、content、read_at、created_at；
read_at 为 null 表示未读。列表按 ID 降序。首次请求默认 page=1，
历史翻页优先保持 page=1 并传递上次返回的 next_before_id，避免新消息到达
时因 offset 改变造成重复或漏项。前端显示时将当前批次反转为时间升序。
消息分页 total 是当前 before_id 范围内的总量；无更多记录时 next_before_id 为 null。
标记已读仅更新当前用户收到且 ID 不超过指定消息的未读记录，返回 updated_count。

权限：买家只能通过商品 ID 发起会话；身份从 JWT 获取，卖家从商品记录派生。
同商品同买家会话唯一，禁止自己联系自己；匿名 401、封禁 403。
第三方（包括非参与的管理员）统一返回 CONVERSATION_NOT_FOUND（404）。
下架商品禁止建立新会话，普通卖家下架不影响已有会话。
违规下架及逻辑删除的历史记录仍可查看，但禁止继续发送。
对方账号被封禁时不允许发送。重复标记已读不重复更新。
目前不改商品原联系方式字段，不支持撤回或群聊。

## 数据库

新数据库在 db/init/01_schema.sql 中创建两张表。
已初始化的本地数据库使用 db/migrations/02_create_message_tables.sql 增量迁移；
禁止为该迁移重建现有数据库或删除数据卷。
迁移脚本 CREATE TABLE IF NOT EXISTS 可重复执行，但不会修复已存在的错误结构；
执行后检查 SHOW CREATE TABLE，并在共享环境由成员 7/11 协调审核。

## WebSocket 通知（第二阶段）

`/api/v1/messages/ws` 为单进程实时刷新通知。连接成功后 5 秒内发送：

```json
{"type":"authenticate","access_token":"<JWT>"}
```

服务器回复 `{"type":"ready"}` 后，收到 `{"type":"messages.changed"}`
即通过 REST 刷新会话列表、当前历史消息和未读数量。通知不含消息内容。
创建会话、发送成功和已读状态实际发生变化时，双方在线连接均得到通知；
只有数据库成功提交后才安排推送。

* 客户端可发送纯文本 `ping`，服务器回复 `{"type":"pong"}`。
* 空闲时服务端每约 20 秒发送 heartbeat，并重新验证 JWT 和账号状态。
* 4401 未认证/过期；4403 封禁；4429 连接数超限；1008 协议/Origin 不允许。
* 单进程内存通知，不保证断线期间送达；重新连接时必须通过 REST 补齐数据。
* 多进程、多实例部署需共享消息代理（例如 Redis Pub/Sub）。
* 局域网前端 Origin 需要加入后端 CORS_ORIGINS；生产环境使用 HTTPS/WSS。

## 私信图片附件（第三阶段）

已部署数据库执行 `db/migrations/03_create_message_images.sql`（需先完成 02）。
新安装由 init 脚本创建附件表。旧文字消息无需迁移，历史消息响应新增
`message_type`（text / image）。图片消息 content 固定为 [图片]；
文字消息即使内容恰好相同也不会被误认成图片。

- POST /conversations/{id}/images：multipart/form-data，字段 file，返回 201 和 MessageItem。
  支持静态 JPEG/PNG/WebP，输入最大 5 MiB、2000 万像素；统一重新编码成 JPEG，
  最长边不超过 2000 px、输出最大 2 MiB，透明区域填白，移除原文件元数据。
- GET /conversations/{id}/messages/{message_id}/image：Bearer 鉴权，返回 image/jpeg
  二进制而非 JSON，禁止公共缓存；非会话成员、错误会话或非图片消息不可取得图片。
- 图片字节存入独立 message_images 表，与消息在同一 UoW 内提交或回滚；
  历史分页不包含二进制。未读数、会话预览、发送限制和 WS 通知与文字消息一致。
- MVP 采用 MySQL 内存有界的附件方案，不使用公共静态 URL。正式部署需评估数据库
  增长、上传请求体上限（反向代理建议约 6 MiB）、max_allowed_packet 和备份容量。

## 跨业务会话（第四阶段）

执行 04 扩展会话对象，05 同步失物图片字段。已有商品会话、文字和图片附件不搬迁。
新库 init 已包含上述结构。旧库须先执行 02/03，再执行 04/05；04/05 基于字段是否存在
跳过已初始化的结构，不修复任意异常表结构。迁移后核对 SHOW CREATE TABLE。

POST /conversations 现在接受三个字段之一（必须且仅能提供一个）：
- product_id：原行为保持不变。
- lost_found_id：仅未完结且正常的寻物/拾物信息可由非发布者开启，会话按信息+联系者唯一；
  发布者通过消息中心回复，不能随意指定对方。完结后只读。
- errand_id：仅有效接单关系的发布者或接单人可开启同一会话，待接单或已完成不能新建；
  进行中、待确认可发送，完成后历史只读。第三方不能伪造接单关系。

创建入口在详情页，跑腿也支持个人中心任务详情；接单成功后显示联系按钮，
不在接单事务内强行创建空会话。后台管理员不额外拥有会话读取权限。

ConversationItem 新增 subject_type (product/lost_found/errand)、subject_id、
subject_title、subject_status、subject_location、subject_end_location、
subject_fee_cents（分的十进制字符串）、subject_image_url 和 can_send。
既有 product_id/title/status 对非商品会话为 null；原 buyer_id/seller_id
仍保留，兼容既有客户端及推送。在非商品会话中分别表示联系者/接单人及发布者。
三类会话共用 messages、message_images、未读数、已读和 WebSocket 通知。
违规下架或删除的相关业务内容不再允许发消息，但仍允许会话参与者读取历史。
