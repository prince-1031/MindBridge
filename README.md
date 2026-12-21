# MindBridge

一个可以逐轮回看检索过程的中文问答工作台。用心理健康科普短文做例子，回答里的编号可以点开看原文。如果回复跑题，可以沿着这一轮的 Trace 看系统理解了什么、查到了什么、最后引用了什么。

[启动工作台](#快速开始) · [看一次检索误判](docs/OPEN_SOURCE_OPTIMIZATIONS.md) · [读后端流程](docs/ARCHITECTURE.md) · [文档索引](docs/README.md)

![回答、来源编号和对话历史](docs/cited-chat.jpg)

## 「具体点」指的是哪句话？

我用下面这段对话检查上下文有没有接错。把它们按顺序发到同一个会话里，第三句最值得看。

| 输入 | 路由 | 交给检索器的文字 |
| --- | --- | --- |
| 如何改善睡眠习惯？ | `knowledge` | 如何改善睡眠习惯？ |
| 我上个问题是什么？ | `recall` | 直接读历史，跳过检索 |
| 具体点 | `knowledge` | 如何改善睡眠习惯？ 具体点 |
| 如何继续学习吉他？ | `knowledge` | 如何继续学习吉他？ |

如果只拼接上一条消息，第三句会接到「我上个问题是什么」。如果看到「继续」就拼接，第四句又会把睡眠带到吉他上。

[路由测试](backend/test_workflows.py)覆盖了这两种情况。现在只有整句符合短追问规则时，[路由器](backend/routing.py)才向前找主题，跳过问候、回顾和其他短追问。追踪里只记 `follow_up` 这个原因码。要看检索器实际收到了什么，可以读测试里拦截 `retrieve` 的那几行。

这个办法有个明确的限制。用于补全的窗口只有最近八条消息，用户和助手的消息都算。主题滑出窗口之后，单说「具体点」就接不上了。

## 找对了主题，为什么还会答错？

即使第四句正确切换到吉他，检索仍可能给出压力管理资料。我在只含四篇内置短文的空白工作区里，用「如何学习吉他」和「如何练习吉他」做了对照。前一句的「学习」命中了《压力与专注》，后一句没有片段通过筛选。[复现实验与逐题分析](docs/OPEN_SOURCE_OPTIMIZATIONS.md)

扩展语料上，我把「库里有资料时排得准不准」和「没资料时会不会乱选」分开统计。

| 方法 | 首位命中 ↑ | MRR@3 ↑ | 库外问题误选资料 ↓ |
| --- | ---: | ---: | ---: |
| 字符哈希向量 | 24/28 | 0.9107 | 10/12 |
| BM25 | 27/28 | 0.9643 | 3/12 |
| 双路融合并要求词法命中 | 27/28 | 0.9643 | 3/12 |

这组题里，BM25 单独使用就追平了混合方案。两路的筛选条件也不同，单看这张表无法判断 RRF 的独立贡献。这里测的是固定短文上的检索表现，回答是否可靠还需要核对原文。

安装后端依赖后，在根目录用虚拟环境运行 `python scripts/verify.py`，可重跑测试和[检索评估](backend/evaluate.py)。结果保存在 `.tmp/retrieval-metrics.json`，不需要模型密钥。

## 快速开始

> 单账号教学工作区，请只用虚构输入。系统不做诊断或临床风险评估，没有人工值守，模拟预警不会联系任何人。启用外部模型后，问题、部分历史和检索片段会发给服务商，规则脱敏可能遗漏个人信息。

准备 Docker Compose 和 Python 3。在项目根目录运行，已有 `.env` 时跳过第一行。

```sh
python init_env.py
docker compose up -d --build --wait --wait-timeout 240
docker compose ps
```

打开 [127.0.0.1](http://127.0.0.1/)，首次用 `.env` 中的 `APP_TOKEN` 初始化账号。之后用用户名和密码登录。[重置密码与数据恢复](docs/DEPLOYMENT.md#账号与密码)

没有模型密钥也能跑检索、查看原文和追踪。配置模型后，资料不足时会跳过生成，模型超时或引用编号无效时会回退到摘录。打开[追踪面板](docs/trace.jpg)，可以对照生成结果和最终引用。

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

项目默认模型名为 `deepseek-flash`，可通过 `LLM_MODEL` 修改。密钥只填写根目录 `.env` 的 `LLM_API_KEY`。[DeepSeek 接口说明](https://api-docs.deepseek.com/zh-cn/)本地后端每次读取模型配置，修改后刷新页面即可。可用 `.\.venv\Scripts\python backend/check_model.py` 发起一次计费连通性检查。无密钥时采用资料摘录与规则回答，服务失败时页面标明回退。

</details>

## 另外两处可以直接验证的设计

- **同一会话连发两条消息。** 后一轮要读到前一轮保存的答案。另一个会话无需等它结束。[并发测试](backend/test_optimizations.py)用事件暂停第一轮，检查另一个会话能否先完成。
- **后台生成报告时中断。** 在「异步任务」提交「生成报告 学习与休息」，展开执行记录看每次尝试的 Trace。[队列测试](backend/test_job_store.py)用可控时钟模拟租约到期，再让旧执行者返回，检查它能否覆盖新结果。[恢复过程](docs/QUEUE.md)

前端使用 Vue 3 和 TypeScript，后端使用 FastAPI 和 SQLAlchemy。Compose 通过 Caddy 提供同源入口，运行 MySQL、Redis 与 Chroma。默认只监听本机。内置科普材料参考 [WHO 压力科普](https://www.who.int/news-room/questions-and-answers/item/stress)，仅供演示。
