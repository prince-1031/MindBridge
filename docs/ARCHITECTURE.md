# 一条聊天消息在后端经历了什么

以同一会话的第三句「具体点」为例。前两句分别问了睡眠习惯、回顾了上个问题。这次请求要做两件事，先找到「具体点」指代的主题，再判断资料够不够回答。

```mermaid
flowchart TD
  A["POST /api/chat"] --> B["校验登录、字段与会话"]
  B --> C["建立 Trace，记录用户消息"]
  C --> D{"安全检查与意图路由"}
  D -->|安全分支| S["审核输出"]
  D -->|明确工具命令| T["MCP stdio"] --> S
  D -->|其余请求| M["读近期消息，解析短追问"]
  M -->|回顾| R["从历史消息中取回答"] --> S
  M -->|问候| G["协调者组织回答"]
  M -->|知识问题| K["BM25 与 Chroma 检索"]
  K --> F["融合、筛选，最多三个片段"] --> G
  G --> S
  S --> P["提交助手回复、Trace 与相应上下文"]
  P --> U["需要时发布新版本缓存"]
```

## 一个会话，多次执行

[接口层](../backend/main.py)用 `conversation_id` 找对话。[Harness](../backend/runtime.py)在对应会话锁内检查记录是否存在。找不到旧会话就返回 404，此时还没有 Trace。会话有效才创建新的 `trace_id`，这一轮的任务、工具调用和消息都可以按它查询。

[路由器](../backend/routing.py)先识别安全信号和显式工具指令，这两条分支跳过记忆。其余请求读取近期消息，短追问才进一步解析主题。回顾问题时要找最近的用户提问，补全「具体点」时则要跳过回顾指令。两处读取同一份历史，选择规则不同。

## 三个角色如何交接

[协调者](../backend/agents.py)确定路由并组织回答。知识分支才调用检索角色。输出审核是最后一步。Blackboard 在这里记录角色领取任务、结束状态和结构化结果。下一步由 Python 控制流决定，角色之间直接传递数据。一次回顾可以只出现协调和审核两个任务，且完全不调用模型。

| 追踪中看到的结果 | 可以推断什么 |
| --- | --- |
| `CoordinatorAgent.reason = follow_up` | 命中了短追问补全规则。追踪结果没有额外保存拼接后的检索串 |
| `KnowledgeAgent.passages` | 将片段和同位置的 `documents` 对照，可以找到来源与两路排名 |
| `generation.outcome = no_evidence` | 检索后没有合适的依据，跳过模型调用 |
| `generation.outcome = timeout` 且整轮成功 | 模型执行超时，仍可能由本地资料完成回答 |
| `SafetyAgent.citations` | 审核结束时的引用数，可能少于候选数 |

这些字段位于 [Trace 详情](API.md) 的 `tasks[].result` 中。协调任务包含检索子任务的耗时，直接相加会重复计算。模型自己的时间在 `generation.ms`。整轮计时结束于审核之后，前端等待还包括写库和传输。

## 数据放在哪里

- 开发模式用 SQLite 和嵌入式 Chroma。Compose 中 Vue 与 API 共用 Caddy 入口，SQL 换成 MySQL，Redis 和 Chroma 独立运行。两套环境各有自己的账号和数据。
- 登录会话保存在 SQL。Redis 只缓存对话上下文，缓存丢失时由 [MemoryManager](../backend/memory.py) 回源。消息和引用快照仍保存在[业务表](DATABASE_DESIGN.md)中，请用虚构资料演示。
- `POST /api/jobs` 写入 SQL 队列。后台消费者也走 Harness，但会额外核对本次尝试是否仍有提交权。退出浏览器不会取消已受理的任务。[中断恢复](QUEUE.md)
