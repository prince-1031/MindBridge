# 数据库设计
SQLAlchemy 模型在 backend/db.py，迁移在 backend/migrations/versions。所有时间字段均为 UTC Unix 毫秒。业务对象使用 32 位十六进制 UUID，消息用自增整数保证回放顺序。

```mermaid
erDiagram
 users ||--o{ login_sessions : authenticates
 conversations ||--o{ agent_traces : contains
 conversations ||--o| memory_summaries : summarizes
 agent_traces ||--o{ messages : records
 agent_traces ||--o{ agent_tasks : assigns
 agent_tasks ||--o| agent_artifacts : produces
 agent_traces ||--o{ tool_calls : invokes
 async_tasks o|--o| agent_traces : latest
 async_tasks ||--o{ job_attempts : attempts
 job_attempts o|--o| agent_traces : execution
 documents ||..o{ ChromaChunks : indexes
```

|表|主键与约束|主要读写|
|---|---|---|
|users|整数 id 主键，username 唯一|工作区账号，password_hash 保存带版本和随机盐的 scrypt 结果|
|login_sessions|token_hash 主键，user_id 外键索引，expires_at 索引|登录凭证的 SHA-256 摘要及过期时间。退出删除当前会话，重设密码撤销该账号全部会话|
|conversations|id，updated 索引|会话标题、缓存版本、最近更新时间|
|messages|id，trace_id 外键索引|输入和审核后的输出；sources 保存当时的引用快照|
|agent_traces|id，conversation_id 外键索引|意图、状态、事件列表、总耗时|
|agent_tasks|id，trace_id、agent 索引|记录一次执行中的各角色和耗时，协调者包含子步骤时间|
|agent_artifacts|task_id 同时是主键和外键|保存路由、记忆来源、模型用量、召回文档 ID 与通道排名、过滤标记或引用数|
|tool_calls|id，trace_id 外键索引|工具名、状态和耗时，不记参数|
|documents|id|脱敏文本、文件名、片段数。向量元数据按 doc 和 part 回查|
|memory_summaries|conversation_id 同时是主键和外键|累计摘录，最多 600 字|
|async_tasks|id，key_hash 唯一，status 索引|记录尝试次数、下次执行时间和最近一次 Trace|
|job_attempts|job_id 与 number 联合主键，trace_id 唯一，outcome 与 deadline 联合索引|保存每次领取、到期和结束时间，按期限回收中断任务。详见[队列恢复](QUEUE.md)|
|settings|name|首次初始化标记及技能开关|

迁移 [91fc2d78a410](../backend/migrations/versions/91fc2d78a410_job_attempts.py) 增加任务尝试明细。此前的尝试不补造历史，旧任务的 `attempts` 可以大于明细行数。

迁移 `40b2b03d6c71` 在原有业务表之外增加账号和登录会话表，不重写对话、文档和任务。工作区只创建 id 为 1 的账号，主键约束可阻止并发初始化产生多个账号。数据属于同一个工作区，尚无多用户隔离。

MCP 进程单独使用 data/tools.db 的 records 表，按幂等键保留报告及备注。向量和 SQL 无分布式事务，重建使用新向量卷并以 SQL 原文为准。删除文档不会清除旧消息、备份或历史引用。勿用真实患者资料。
