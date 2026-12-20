# MindBridge 智能体平台

面向心理健康知识学习的多智能体演示项目。一个问题可以沿着会话、引用、智能体任务和工具记录追溯到最终回复。

**仅使用虚构内容。** 单个共享演示工作区，不提供诊断、风险分级、人工值守或紧急服务。遇到紧急危险请联系当地紧急服务。启用模型会把脱敏后的问题、历史摘录及相关资料发送给模型服务商。规则无法识别所有隐私或危险场景。

![工作台](docs/dashboard.jpg)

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

### Windows 开发版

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

## 三分钟演示
1. 发起对话，输入“请用两句话介绍考试压力管理和睡眠习惯，分别标注来源。”点击回复中的编号，核对原始片段，再输入“还记得上个问题吗”验证记忆。
2. 打开[执行追踪](docs/trace.jpg)，查看上下文来源、召回数量、模型耗时、Token 用量与最终引用数。测试机器没有 Redis 时会显示数据库读取。
3. 进入[知识库](docs/retrieval.jpg)，检索“考试压力大，晚上睡不着，有哪些调整方法？”，切换混合检索、关键词、向量，对比各路排名。内置的四段示例资料参考 [WHO 压力科普](https://www.who.int/news-room/questions-and-answers/item/stress)，为教学改写。
4. 异步任务提交“生成报告 学习与休息”，查看工具调用与结果。追加备注和模拟预警也可用同名前缀，预警不会发送外部消息。

![真实模型问答和来源](docs/cited-chat.jpg)

## 测试与评估

安装后端依赖后，在项目根目录执行 `python scripts/verify.py`（使用项目虚拟环境）。一次运行包含 33 项后端测试和两组检索对照。测试使用临时 SQLite、嵌入式 Chroma、模拟模型与真实 MCP 子进程，无需配置模型密钥或启动 Docker。

评估结果保存在 `.tmp/retrieval-metrics.json`。扩展集包含 28 道库内题和 12 道库外题。混合检索的首条命中率或 MRR@3 低于 27/28，或库外误选超过 3 道时，脚本返回非零退出码。变更语料或样本后需复核基线。

也可分开运行测试和评估。

```powershell
Set-Location backend
..\.venv\Scripts\python -m pytest -q
..\.venv\Scripts\python evaluate.py
Set-Location ..
```

自动化测试使用隔离数据库与模拟模型，MCP 以真实子进程运行。另已通过本机聊天接口实测 DeepSeek。扩展评估包含 12 篇短文、28 道有目标资料的问题和 12 道库外问题。下表的“库外误选”指在库外问题的前三条候选中至少有一条通过资料筛选，越少越好。

|检索方式|首条命中|HitRate@3|MRR@3|库外误选|
|---|---:|---:|---:|---:|
|原有字符哈希向量|24/28|0.9643|0.9107|10/12|
|BM25 关键词|27/28|0.9643|0.9643|3/12|
|混合检索|27/28|0.9643|0.9643|3/12|

小样本上混合检索和 BM25 的扩展集结果相同。原始 12 题的混合检索首条命中仍为 11/12。指标只描述检索，不代表模型回答正确率或医学可靠性。见[开源设计参考、评估方法和失败案例](docs/OPEN_SOURCE_OPTIMIZATIONS.md)。

## 发布和学习

本机实测通过 DeepSeek 对话、知识检索、Redis 记忆、异步报告、容器重启和隔离数据库恢复。默认仅允许本机访问，尚未发布公网。参见 [部署与恢复](docs/DEPLOYMENT.md)、[项目进度](docs/PROGRESS.md)、[架构](docs/ARCHITECTURE.md)、[数据模型](docs/DATABASE_DESIGN.md)、[API](docs/API.md)、[技术难点](docs/TECHNICAL_DECISIONS.md)、[学习计划](docs/INTERVIEW_STUDY_PLAN.md) 和 [简历草稿](docs/RESUME.md)。

| 课程 | 源码跟读 | 打印版 |
|---|---|---|
| Day 1 | [从聊天框到一条回复](docs/DAY01_NOTES.md) | [PDF](output/pdf/MindBridge-Day01.pdf) |
| Day 2 | [Python 异步与并发](docs/DAY02_NOTES.md) | [PDF](output/pdf/MindBridge-Day02.pdf) |
| Day 3 | [FastAPI 与 Pydantic](docs/DAY03_NOTES.md) | [PDF](output/pdf/MindBridge-Day03.pdf) |
