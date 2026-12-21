# MindBridge · 可追溯的多轮知识问答

用户问完「如何改善睡眠习惯」，接着问「还有呢」，系统应该查什么？如果中间又问了「我上个问题是什么」，下一句「具体点」还能接上原来的话题吗？

MindBridge 用心理健康科普资料演示这类对话。点击答案中的编号可以核对原文，打开执行追踪可以查看路由原因、检索结果、模型耗时和工具调用。

[运行项目](#快速开始) · [路由策略](backend/routing.py) · [问答追踪](docs/trace.jpg) · [检索评估](#检索评估) · [队列故障恢复](docs/QUEUE.md) · [架构图](docs/ARCHITECTURE.md)

![问答工作台中的回答与资料来源](docs/cited-chat.jpg)

## 跟踪一次追问

下表是同一会话的输入和检索行为。[回归测试](backend/test_workflows.py)覆盖多轮请求和话题切换。

| 用户输入 | 处理方式 | 送入检索的内容 |
| --- | --- | --- |
| 如何改善睡眠习惯 | 新问题 | 如何改善睡眠习惯 |
| 还有呢？ | 沿用近期主题 | 如何改善睡眠习惯 还有呢？ |
| 我上个问题是什么？ | 从会话记录中回顾 | 跳过检索 |
| 具体点 | 跳过回顾指令和简短追问 | 如何改善睡眠习惯 具体点 |
| 如何继续学习吉他？ | 完整的新问题 | 如何继续学习吉他？ |

**为什么要区分追问和新问题？** 只要看到「继续」就拼接上一轮，会把睡眠资料带入吉他问题。现在只对独立的简短追问回看近期消息。只读取用户提问，跳过问候、回顾和其他简短追问。窗口内找不到主题时保留当前输入。这个策略可解释，但对没覆盖的口语表达仍会漏判。

## 从请求到回复

| 代码入口 | 关键取舍 |
| --- | --- |
| [FastAPI](backend/main.py) → [Harness](backend/runtime.py) | 先检查会话，再建立 Trace。同一会话按顺序执行，避免下一轮读到尚未写完的消息。 |
| [路由](backend/routing.py) → [智能体](backend/agents.py) | 安全规则优先于工具指令。智能体按显式流程协作，只有知识问答需要查资料。任务记录保存路由原因码，不额外保存拼接后的问题。 |
| [检索](backend/rag.py) → [排序](backend/retrieval.py) | 合并 BM25 与 Chroma 的排名，再筛选可引用片段。无合适依据时跳过模型，引用编号无效时回退到资料摘录。 |
| [会话记忆](backend/memory.py) → [执行追踪](frontend/src/TraceDialog.vue) | 数据库提交后更新 Redis。缓存不可用时从数据库恢复。Vue 追踪面板把任务、来源和耗时放在同一轮对话中。 |
| [工具](backend/tools.py) → [后台任务](backend/jobs.py) | 明确指令可以调用 MCP。[任务存储](backend/job_store.py)按尝试编号校验提交权，回复与任务完成状态一同提交。当前按单进程工作区设计。 |

## 检索评估

在相同的扩展语料上比较三种策略。库内题按目标文档的首次出现位置计分。库外题没有目标资料，只要前三个候选中有片段通过依据筛选，就记为一次误选。

| 策略 | 首条命中率 ↑ | MRR@3 ↑ | 库外误选率 ↓ |
| --- | ---: | ---: | ---: |
| 字符哈希向量 | 85.7% | 0.9107 | 83.3% |
| BM25 关键词 | 96.4% | 0.9643 | 25.0% |
| 混合排序与关键词筛选 | 96.4% | 0.9643 | 25.0% |

**结果如何解读？** 混合方案比纯向量更少误选，但在这组小样本上与 BM25 持平。不能据此断言融合排序本身带来提升。扩展集有 12 篇短文、28 道库内题和 12 道库外题，指标只反映离线检索表现。查看[评测代码](backend/evaluate.py)、[扩展样本](backend/eval_extended.json)和[失败案例](docs/OPEN_SOURCE_OPTIMIZATIONS.md)。

安装后端依赖后，在根目录用项目虚拟环境执行 `python scripts/verify.py`。它使用临时 SQLite、嵌入式 Chroma、模拟模型和真实 MCP 子进程，无需模型密钥。结果写入 `.tmp/retrieval-metrics.json`。基线检查失败时命令以非零状态退出。

> **使用边界**　单账号演示工作区，请仅输入虚构内容。平台不提供诊断、临床风险评估、人工值守或真实报警。启用外部模型后，脱敏后的问题、历史摘录和相关资料会发送给模型服务商，规则无法识别所有隐私信息。

## 快速开始

### Docker 版

新环境需要 Docker Compose 和 Python 3。先启动 Docker，在项目根目录执行以下命令。已有 `.env` 时跳过第一行，保留现有配置。

```sh
python init_env.py
docker compose up -d --build --wait --wait-timeout 240
docker compose ps
```

打开 [本机工作台](http://127.0.0.1/)。本项目为单账号工作区，不开放公开注册。

1. 首次打开时，在“初始化口令”中粘贴项目根目录 `.env` 里 `APP_TOKEN=` 后面的值。请勿填写 DeepSeek 密钥。
2. 设置用户名和 12–128 个字符的独立密码，确认后点击“创建账号并进入工作台”。升级前的对话和知识库继续保留。
3. 以后使用用户名和密码登录。登录有效期为 12 小时，刷新网页会保留登录。右上角可退出。忘记密码时参见[重置密码](docs/DEPLOYMENT.md#账号与密码)。

<details>
<summary>Windows 开发环境与模型配置</summary>


如需直接调试 Python，执行 `.\start.ps1`，访问 [开发工作台](http://127.0.0.1:8018)。用 Ctrl+C 结束前台进程。开发版使用 SQLite 和嵌入式 Chroma。账号、对话和文档均与 Docker 版分开，第一次使用各版本时分别设置账号。

在新机器上可使用 Python 3.12、Node 24 及 PowerShell 完成首次初始化。

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python init_env.py
.\start.ps1
```

[DeepSeek 官方文档](https://api-docs.deepseek.com/zh-cn/) 对应模型 deepseek-flash。密钥只填写根目录 .env 的 LLM_API_KEY。本地后端每次读取模型配置，修改后刷新页面即可。可用 `.\.venv\Scripts\python backend/check_model.py` 发起一次计费连通性检查。无密钥时采用资料摘录与规则回答，服务失败时页面标明回退。

</details>

## 三分钟演示

1. 发起对话，输入“请用两句话介绍考试压力管理和睡眠习惯，分别标注来源。”点击回复中的编号，核对原始片段，再输入“还记得上个问题吗”验证记忆。
2. 打开[执行追踪](docs/trace.jpg)，查看上下文来源、召回数量、模型耗时、Token 用量与最终引用数。测试机器没有 Redis 时会显示数据库读取。
3. 进入[知识库](docs/retrieval.jpg)，检索“考试压力大，晚上睡不着，有哪些调整方法？”，切换混合检索、关键词、向量，对比各路排名。内置的四段示例资料参考 [WHO 压力科普](https://www.who.int/news-room/questions-and-answers/item/stress)，为教学改写。
4. 异步任务提交“生成报告 学习与休息”，展开「执行记录」查看每次尝试的耗时和追踪。追加备注和模拟预警也可用同名前缀，预警不会发送外部消息。

## 进一步阅读

[接口约定](docs/API.md) · [数据模型](docs/DATABASE_DESIGN.md) · [技术取舍](docs/TECHNICAL_DECISIONS.md) · [部署与恢复](docs/DEPLOYMENT.md) · [工作台截图](docs/dashboard.jpg)

本机已验证 Docker Compose 启动、模型对话、检索、异步报告和数据恢复。默认仅监听本机，仓库不提供公共在线服务。
