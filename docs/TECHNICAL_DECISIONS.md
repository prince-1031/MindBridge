# 几个影响实现的取舍

## 已经有 SQL 任务表，为什么还只跑一个 worker？

后台任务领取有条件更新和租约，能避免两个执行者同时拿到同一次尝试。但两条普通聊天请求可以进不同进程，各自看到一把空闲的会话锁。这样后一条仍可能读到旧的对话记录。[BM25 索引](../backend/rag.py)的失效通知也只在进程内生效。

因此目前只跑一个 Uvicorn worker。[会话锁](../backend/runtime.py)覆盖读上下文、等待模型和保存回复。锁放进弱引用表，另用信号量允许最多四个会话同时进入。这个上限用来约束资源占用，没有做过容量压测。

## 为什么在提交后写缓存？

如果读取第 7 版上下文后立即写缓存，本轮结束时版本已经变为 8。下一轮会找第 8 版，刚写进去的缓存用不上。

现在 [MemoryManager](../backend/memory.py) 在保存回复时把版本和摘要一起推进，SQL 提交后才发布新键，过期时间 900 秒。缓存不可用或内容损坏时回源。聊天、知识问答和回顾进入上下文，保留最近八条消息，每条最多 500 字。较早消息各取开头 60 字，滚动保留最后 600 字。摘录会丢细节，查原话应读消息表。

## 生成回答与执行工具为什么分开？

「生成报告」会留下记录。对这种动作，我用明确前缀触发，在当前请求上先检查安全信号。历史问题只可补充检索主题，不能触发新的工具动作。MCP SDK 负责[发现与调用工具](../backend/tools.py)。工具选择没有交给模型自主决定。

后台重试时，新尝试有新的 Trace，工具调用仍沿用任务 ID。完成标记和助手回复在同一事务里写入。事务回滚时，之前写入的用户消息、失败记录和工具端已经发生的操作可能仍在。[队列语义与故障用例](QUEUE.md)

## 为什么保留两种检索？

本地字符哈希向量无需下载模型，BM25 可以直观看到词面匹配。把两路都留在[知识库页面](retrieval.jpg)，便于拿同一句话查看名次差异。当前短文实验里，混合方案没有超过 BM25。换成语义向量后，需要重建索引并重新检查「必须有词法命中」这条规则。[实验记录](OPEN_SOURCE_OPTIMIZATIONS.md)

## 账号与数据边界

一个工作区只有一个管理员，旧数据都属于该工作区。部署口令只用于初始化。登录凭据采用服务端会话，退出或重设密码时可以撤销，代价是业务请求需查会话表。Redis 不承担登录态。[账号实现](../backend/auth.py) · [部署与恢复](DEPLOYMENT.md)

密码采用 Python 标准库 scrypt，每次生成独立的 16 字节盐，参数为 N=32768、r=8、p=3，单进程最多同时计算两次。参数选择参考 [OWASP 密码存储指南](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html#scrypt)。

Cookie 设置 HttpOnly、SameSite=Strict，HTTPS 下启用 Secure。SQL 仅存随机会话凭证的 SHA-256 摘要。所有写请求要求自定义请求头，前端同源访问，后端拒绝跨站写入。额外成本是每次业务请求都要查询一次会话。参考 [OWASP 会话管理指南](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) 和 [CSRF 防护指南](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)。

脱敏只覆盖部分手机号、长数字、邮箱和密钥格式。安全规则可能误判或漏判，模拟预警不会联系任何人。请勿输入真实病历或其他敏感数据。
