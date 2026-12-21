# MindBridge 文档

看一轮对话时，我通常先看 [Trace](trace.jpg) 的路由原因，再看候选片段和最终引用。这样能分清问题出在理解追问、查资料，还是生成回答。

| 想查什么 | 先读 | 到哪里验证 |
| --- | --- | --- |
| 「还有呢」会接到哪一句 | [请求与协作](ARCHITECTURE.md) | [多轮回归](../backend/test_workflows.py) |
| 有候选却没有引用 | [检索实验](OPEN_SOURCE_OPTIMIZATIONS.md) | [检索对照界面](retrieval.jpg) |
| 任务重试后能否重复写回复 | [执行记录与恢复](QUEUE.md) | [竞争与回滚测试](../backend/test_job_store.py) |
| 为什么限制为单进程 | [技术取舍](TECHNICAL_DECISIONS.md) | [会话锁和缓存测试](../backend/test_optimizations.py) |
| 接口出错后查哪张表 | [HTTP 接口](API.md) | [表关系与持久化](DATABASE_DESIGN.md) |
| 如何升级、备份与恢复 | [部署手册](DEPLOYMENT.md) | [跨进程恢复测试](../backend/test_restart.py) |

[后续验证计划](PROJECT_PLAN.md)列出尚无结论的问题。目录里的 Day 系列是学习笔记，实验结果以对应版本的脚本和数据为准。
