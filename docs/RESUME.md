# 简历项目初稿
**MindBridge · 多智能体知识问答平台** ｜ Python、FastAPI、SQLAlchemy、Chroma、Vue 3、TypeScript
- 自研统一执行入口，编排意图路由、知识检索与安全审核三个智能体，按 Trace ID 关联子任务、工具记录与最终回复。
- 对接 DeepSeek API，使用 BM25 与 Chroma 双路检索和 RRF 排名融合，校验引用编号与原文片段。在 12 篇短文、28 道有目标问题的本地扩展集上，首条命中由纯向量的 24/28 提至 27/28，BM25 单路同为 27/28。
- 以会话锁维持同一会话的消息顺序，支持跨会话并发。在 Trace 展示记忆来源、模型耗时、Token 用量和引用数量。
- 通过 MCP SDK 接入报告、备注与模拟通知工具，以 SQL 队列实现幂等提交、失败重试和死信状态。完成六个交互页面和本地端到端验证。
- 使用 Docker Compose 在本机部署 Caddy 与 Vue 前端、FastAPI、MySQL、Redis 和 Chroma 五个服务。通过 Trace 验证容器重启后从 MySQL 恢复上下文并重新命中 Redis，在隔离环境验证备份可恢复。

面试演示可对照一次实际 Trace 讲解模型回退和工具超时。检索指标仅适用于手工构造的小型回归集，详见[评估方法](OPEN_SOURCE_OPTIMIZATIONS.md)。尚未发布公网，线上用户规模、并发容量和临床有效性均无实测结论。
