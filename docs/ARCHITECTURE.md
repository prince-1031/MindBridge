# MindBridge 架构
面向心理健康知识的教学演示。只使用虚构输入。安全提示不代表临床评估。

```mermaid
flowchart LR
 U[Vue SPA] --> C[Caddy] --> F[FastAPI]
 F --> G[账号与会话验证]
 G --> DB[(MySQL)]
 G --> H[MindBridgeAgentHarness]
 H --> B[SQL Blackboard]
 H --> M[Memory]
 M --> R[Redis]
 M --> DB
 B --> DB
 H --> A[Coordinator]
 A --> K[Knowledge] --> V[Chroma]
 K --> I[内存 BM25]
 DB --> I
 I --> J[RRF 排名和筛选]
 V --> J
 J --> A
 A --> L[可选模型 API] --> N[引用编号校验] --> S
 H --> S[Safety]
 H --> T[MCP stdio] --> P[独立工具进程]
 G --> Q[SQL Queue] --> W[后台消费者] --> H
```

本地开发使用回环地址、SQLite 和嵌入式 Chroma。Compose 使用独立 MySQL、Redis 和 Chroma。两种环境各有一个工作区账号。Vue 启动时先查询会话，再决定渲染初始化表单、登录页或工作台。退出时卸载工作台，释放已加载的聊天和追踪内容。

FastAPI 在业务路由统一注入 `auth.require_user`。会话摘要和有效期写入 SQL，登录状态可以跨服务重启保留。Redis 只缓存对话记忆。账号初始化、登录、退出及会话查询走单独路由，健康检查保持公开。后台任务入队后由服务端执行，退出浏览器不会撤销已提交的任务。

Harness 按会话 ID 排队，最多同时执行 4 个不同会话。入口脱敏并筛查紧急信号，安全提示和显式工具命令跳过记忆读取。知识问题从两个索引取候选，筛选后最多传给模型 3 条资料。缺少依据时直接提示，模型引用越界时回退到本地资料。安全审核后才保存助手回复，SQL 提交成功再发布下一版本缓存。

Trace 使用原有任务成果 JSON 增补记忆来源、模型耗时、用量与引用统计。普通日志不写入模型输入或隐藏推理。业务表仍保存脱敏消息和引用，不能用作真实病历系统。
