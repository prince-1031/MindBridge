# MindBridge 检索与运行时优化记录

## 采用了哪些开源设计

|GitHub 参考|借鉴的设计|本项目落点|
|---|---|---|
|[Haystack · DocumentJoiner](https://github.com/deepset-ai/haystack/blob/main/haystack/components/joiners/document_joiner.py)|将多个检索器的排序结果通过倒数排名融合合并|[retrieval.py](../backend/retrieval.py) 使用片段 ID 汇总名次，不直接相加量纲不同的原始分数|
|[rank_bm25](https://github.com/dorianbrown/rank_bm25/blob/master/rank_bm25.py)|按词频饱和度、文档频率和长度归一化计算相关性|同一模块使用正值平滑 IDF 与倒排表，只遍历匹配词的片段|
|[LlamaIndex · CitationQueryEngine](https://github.com/run-llama/llama_index/blob/main/llama-index-core/llama_index/core/query_engine/citation_query_engine.py)|给资料片段分配明确编号，让生成内容能定位来源|[model.py](../backend/model.py) 构造编号资料，[agents.py](../backend/agents.py) 校验与重排，前端点击编号看快照|
|[OpenAI Agents SDK · Tracing](https://github.com/openai/openai-agents-python/blob/main/docs/tracing.md)|按步骤观察一次运行，并控制敏感输入输出的采集|[runtime.py](../backend/runtime.py) 将结构化统计写入已有 Blackboard，没有接入外部追踪服务|

上述仓库用于设计对照，核心逻辑在本仓库自行实现。没有增加 Agent 框架、外部依赖或数据库表。仍使用原有 Chroma 向量，现有资料无需手动重新上传。

## 一次检索如何工作

1. [rag.py](../backend/rag.py) 与词法索引共用同一套 420 字窗口、360 字步长和片段 ID。Chroma ID 末尾从 0 开始，界面片段号从 1 开始。启动时逐个核对 ID，避免总数一致但实际缺少片段。
2. 一路查询 Chroma 的字符哈希向量。另一路对中文连续双字、英文数字词做 BM25 排序。关键词转换大小写、规范全半角并去掉部分常用双字。每路最多取 max(12, 3K) 条。
3. 对同一片段的各路名次计算 Σ 1/(60 + 名次)。名次从 1 开始，缺席通道贡献 0，平分时优先词法排序。合并时跳过正文完全相同的片段。余弦分数只展示向量通道结果，不是答案可信度。
4. 聊天默认取前三条候选，再保留进入 BM25 候选池的片段。关键词缺失时提示补充资料，不把库外知识请求发给模型。知识库页面可切换单路和混合检索做对照。
5. 如果模型判断候选无法支持回答并返回 NO_EVIDENCE，直接提示资料不足，不展示无关摘录。其他回复的引用按首次出现重排。例如原始引用顺序为 [3]、[1]、[3]，最终显示 [1]、[2]、[1]，快照只存原第 3 和第 1 条。编号缺失、越界或格式不符会回退到首条资料摘录并接受安全审核。编号有效只能证明指向存在，仍应人工核对原文能否支持结论。

![比较检索方法](retrieval.jpg)

## 如何复现

在项目根目录的 PowerShell 运行以下命令。评估使用临时 SQLite 和嵌入式 Chroma，不使用项目密钥或用户上传资料。

```powershell
Set-Location backend
..\.venv\Scripts\python evaluate.py
..\.venv\Scripts\python -m pytest -q
Set-Location ..
.\.venv\Scripts\python scripts/check_local.py
```

2026-12-14 的结果如下。原集为 [eval.json](../backend/eval.json) 的 12 题与 4 篇种子文章。扩展集额外加入 [eval_extended.json](../backend/eval_extended.json) 的 8 篇合成校园资料和 16 道有目标的问题。两组分别用相同的 12 道库外题测试误选。所有文档均只有一段。

|语料|检索|HitRate@1|HitRate@3|MRR@3|筛选后前三含目标|库外误选|
|---|---|---:|---:|---:|---:|---:|
|原集|向量|0.9167|1.0000|0.9444|11/12|6/12|
|原集|BM25|0.9167|0.9167|0.9167|11/12|2/12|
|原集|混合|0.9167|1.0000|0.9444|11/12|2/12|
|扩展|向量|0.8571|0.9643|0.9107|27/28|10/12|
|扩展|BM25|0.9643|0.9643|0.9643|27/28|3/12|
|扩展|混合|0.9643|0.9643|0.9643|27/28|3/12|

HitRate@K 为前 K 项包含目标文档的比例。MRR@K 取首个正确名次倒数的均值，未命中计 0。两者计算原始候选排名。另两列按对话筛选规则统计，向量基线沿用 0.065 余弦阈值，混合检索要求词法命中。库外误选表示至少有一项通过筛选，未测模型是否真的会据此回答。

**解读与反例**

- 扩展集上，BM25 单路和混合的结果相同。不能将收益全部归于 RRF。原集上混合保留了向量通道的前三覆盖，但筛选后仍有一道题缺失。
- “锻炼身体能让人轻松吗”缺少与“运动与放松”资料相同的连续双字，词面筛选会漏掉。“如何学习吉他”会因“学习”误匹配。可在检索测试页复现。
- 样例规模小，开发时观察过错误案例并调整了停用词。它适用于回归检查，未来需要未参与调试的盲测集以及更长的多段文档。没有测量临床有效性、生产规模或模型回答准确率。

## 会话并发与追踪

在 [并发测试](../backend/test_optimizations.py) 中，第一个会话的模型调用被事件阻塞。第二个会话必须在解除阻塞前完成。同一会话的下一轮则必须看到刚保存的回复。该测试验证顺序和隔离，不证明吞吐量。进程内锁与缓存的设计仍要求单个 Uvicorn worker。

缓存测试用内存替身检查事务提交后的版本号、缓存命中、坏数据回源和摘要一致性。真实 Redis、MySQL 与容器部署仍待验证。

[桌面追踪截图](trace.jpg)和[手机追踪截图](trace-mobile.jpg)来自一次真实 DeepSeek 调用。协调智能体的时间包含下游检索、工具或模型调用，不能将父子耗时相加。总耗时截至审核结束，未含最终写库与缓存发布，不等于浏览器端延迟。模型用量仅在供应方返回时展示，普通日志不记录提示词或模型内部推理。
