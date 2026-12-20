# 关键技术选择与限制
1. 同一事件循环内为每个会话使用 asyncio.Lock。无引用的锁经弱引用表回收，另用信号量限制同时活跃会话数为 4。并发上限是资源保护设置，未经过吞吐量基准测试。只启一个 worker，扩至多进程前仍需分布式会话协调、队列租约和数据库原子认领。
2. 三个角色共用显式工作流。Coordinator 调用 Knowledge 和工具，Safety 负责入口信号与出口复核。Blackboard 由单一调度者创建并领取任务，保存结构化成果。工具使用明确中文前缀和 MCP SDK 发现，不允许模型自由执行程序，未启用模型自主 Function Calling。
3. 保留 1024 维字符哈希向量，引入 BM25 倒排索引与 RRF 排名融合。索引在文档增删后失效，下次读取从 SQL 一次构建，避免按片段逐条查库。内存开销随语料增加，目前适用于小知识库。换语义向量模型时需重建并重新评估词面筛选。具体取舍见[优化记录](OPEN_SOURCE_OPTIMIZATIONS.md)。
4. Redis 键含会话版本，TTL 900 秒。原实现读取后写旧版本，回合完成后版本已经变化。现在 SQL 提交后才写新版本，缓存故障或数据异常时回源。新上下文仅纳入 chat、knowledge、recall 路由，保留八条近消息，每条取前 500 字，更早的回合各取 60 字做滚动摘录。原有历史、摘要未重写。
5. 后台消费在主进程运行，失败后等两秒、四秒，第三次失败进 dead。唯一键避免重复提交，工具按任务 ID 去重。进程在聊天提交与任务确认之间退出时可能留下重复会话，语义是至少一次。
6. 上传和聊天脱敏只覆盖部分手机号、长数字、邮箱和部分密钥格式。高风险词表与输出过滤可能误判或漏判，不能用于监测、诊断或替代人工。模拟预警不联系任何人。敏感数据不得用于演示。安全提示参考 [WHO 求助说明](https://www.who.int/news-room/questions-and-answers/item/suicide)。
7. 原工作区已有对话和文档，采用单账号登录并关闭公开注册。部署口令只用于首次设置。密码采用 Python 标准库 scrypt，每次生成独立的 16 字节盐，参数为 N=32768、r=8、p=3，单进程最多同时计算两次。参数选择参考 [OWASP 密码存储指南](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html#scrypt)。
8. 选择服务端会话，便于退出和重置密码时立即撤销。Cookie 设置 HttpOnly、SameSite=Strict，HTTPS 下启用 Secure。SQL 仅存随机会话凭证的 SHA-256 摘要。所有写请求要求自定义请求头，前端同源访问，后端拒绝跨站写入。额外成本是每次业务请求都要查询一次会话。参考 [OWASP 会话管理指南](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) 和 [CSRF 防护指南](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)。
