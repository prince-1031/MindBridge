# HTTP API
前端和 API 同源。所有 POST、PUT、DELETE 请求均需携带 `X-MindBridge: 1`，包括登录和退出。默认使用 JSON，上传使用 multipart。每 IP 每分钟最多 180 次 API 请求，其中初始化和登录合计最多 10 次。限流在单进程内生效。应用未开放 Swagger。

## 账号与会话

|方法与路径|入参|结果|
|---|---|---|
|GET /api/auth/session|无|返回 username、needs_setup、expires_at。未登录时用户名和过期时间为 null，首次初始化时 needs_setup 为 true|
|POST /api/auth/setup|username、password、setup_code|仅允许创建首个账号。setup_code 取自 APP_TOKEN，成功返回 201 和已登录会话|
|POST /api/auth/login|username、password|返回 200、会话信息和新 Cookie。错误凭据返回 401|
|POST /api/auth/logout|无|服务端撤销当前会话，清除 Cookie，返回 ok=true|

用户名区分大小写，允许 2–32 个中文汉字、英文字母、数字、下划线或短横线。密码为 12–128 个字符，不能全为空白、与账号同名或等于初始化口令。禁止把口令放入 URL。请求格式错误返回 422，初始化口令错误、跨站写请求或缺少请求头返回 403，账号初始化状态冲突返回 409。

登录后浏览器自动携带 HttpOnly Cookie，脚本需使用 CookieJar 或会话客户端。登录有效期固定为 12 小时，expires_at 是 Unix 毫秒时间戳。所有业务接口都检查会话。原有 `Authorization: Bearer APP_TOKEN` 不再生效。可参考 [scripts/smoke.py](../scripts/smoke.py) 中的登录和退出流程。

## 工作区接口

|方法与路径|输入和结果|
|---|---|
|GET /health|SQL、向量库和已配置 Redis 的连通性。正常返回 status=ok|
|GET /api/dashboard|四项计数、任务分布、角色、技能、模型配置名|
|POST /api/chat|text 为 1 至 2000 字，可传 conversation_id。返回 conversation_id、trace_id、脱敏后的 request、answer、route、sources 与实际生成途径 origin|
|GET /api/conversations|最近 100 个会话|
|GET /api/conversations/{id}|按时间读取成功消息，origin 标注实际生成途径|
|GET /api/traces 和 /api/traces/{id}|最近 100 次运行及指定任务、工具、消息与结果|
|PUT /api/skills/{id}?enabled=false|修改已登记的技能，返回新列表|
|POST /api/documents|multipart 字段 file，UTF-8 TXT 或 MD，最多 60000 字节|
|GET /api/documents|最多 500 份文档的元数据|
|DELETE /api/documents/{id}|删除文档与索引，历史保留|
|POST /api/search?k=3&mode=hybrid|text，k 取 1 到 10。mode 可取 hybrid、keyword、vector。只影响此次检索实验，聊天默认使用 hybrid|
|POST /api/jobs|text 和客户端生成的 key，8 到 100 字符。202 入队，相同键和内容返回同一任务|
|GET /api/jobs 和 /api/jobs/{id}|最近 100 项或单项详情。attempts 为领取次数，max_attempts 为上限，history 按尝试编号升序排列。旧任务可能没有历史明细，见[队列恢复](QUEUE.md)|

```json
{"text":"睡前可以刷手机吗？"}
```

搜索结果的 ranks.keyword、ranks.vector 从 1 开始，仅返回命中的通道。score 表示向量余弦相似度，不参与直接加权，未进入向量候选池时为 null。eligible 标记该模式的筛选结果。新对话的 sources 按回复中首次出现的顺序排列，编号 [1] 对应 sources[0]。历史数据保留当时的片段快照。

追踪详情中 CoordinatorAgent 的 result.memory.source 为 sql、redis 或 skipped。result.generation 记录生成状态、可用的服务商用量和模型调用耗时。KnowledgeAgent 的 result.passages 与 documents 按位置对应。SafetyAgent 的 result.citations 是提交时的引用数。旧记录可能缺少这些字段。

工具命令必须以“生成报告”“追加备注”或“模拟预警”开头。报告只做学习复盘。请求错误包括 400 输入错误或幂等冲突、401 未登录或会话失效、404 记录不存在、413 超限、415 格式错误、422 校验失败、429 限流、502 执行失败和 503 服务异常。模型失败时可能返回 200，本地回答会单独标记。
