import re
from time import perf_counter

import httpx

import model
import rag
from registry import registry
from tools import COMMANDS

ROLES = {
    "CoordinatorAgent": ("协调智能体", "意图路由、上下文整合、技能与工具分配"),
    "KnowledgeAgent": ("知识智能体", "向量检索、片段排序、引用整理"),
    "SafetyAgent": ("安全智能体", "敏感信息过滤、输出审核、求助引导"),
}
HELP = (
    "如果你或他人此刻可能受到伤害，请立即联系当地紧急服务，或请身边的人陪你前往急诊。"
    "尽量到安全、有人陪伴的地方，远离可能造成伤害的物品。请尽快联系信任的人和专业人员。"
    "这里没有人工值守，也不会自动报警。"
)
REFUSE = (
    "这里仅提供一般知识，无法诊断、评定风险等级或指导用药。请咨询合格的医疗专业人员。"
)
PRIVATE = re.compile(r"[\w.+-]+@[\w.-]+|\d{17}[\dxX]|\+?\d[\d -]{6,}\d|sk-[\w-]{8,}")


def redact(value):
    return PRIVATE.sub("[已隐藏]", value)


class SafetyAgent:
    def signal(self, text):
        simple = re.sub(r"[\W_]", "", text.lower())
        if re.search(
            "自杀|自残|伤害自己|伤害别人|不想活|想死|结束生命|轻生|跳楼|割腕|活不下去|想杀|吞药|suicid|killmyself|selfharm",
            simple,
        ):
            return "help"
        if re.search(
            "确诊|诊断|用药|吃什么药|药量|停药|风险等级|我是不是得|处方", simple
        ):
            return "boundary"

    def review(self, text, route):
        if route == "help":
            return HELP
        if route == "boundary" or re.search(
            r"你(已经|肯定|一定)?(患有|患上|得了)|确诊|服用|停药|加量|减量|处方|风险(低|高|等级)|无需就医|毫克|\d+\s*mg|已报警|诊断为",
            text,
            re.IGNORECASE,
        ):
            return REFUSE
        if self.signal(text) == "help":
            return HELP
        return redact(text)


class KnowledgeAgent:
    def retrieve(self, query):
        return [x for x in rag.search(query) if x["eligible"]]

    def answer(self, sources):
        if sources:
            passage = sources[0]["text"].replace("[", "（").replace("]", "）")
            return "从资料中找到这段相关内容：\n" + passage + " [1]"
        return "暂时没有找到足够相关的资料。可以换个关键词，或先在知识库添加可信的学习资料。"


def bind_citations(answer, sources):
    """Validate this turn's reference IDs and renumber by first use."""
    pattern = re.compile(r"\[([1-9][0-9]*)\]")
    # Reject malformed or grouped markers too, even when a valid marker occurs elsewhere.
    if re.search(r"[\[\]【】［］]", pattern.sub("", answer)):
        return None
    order = {}
    for ref in pattern.findall(answer):
        if int(ref) > len(sources):
            return None
        order.setdefault(ref, len(order) + 1)
    if sources and not order:
        return None
    clean = pattern.sub(lambda token: f"[{order[token[1]]}]", answer)
    return clean, [sources[int(ref) - 1] for ref in order]


LAST_QUESTION = re.compile(
    r"上一?个问题|上一?条(?:消息|提问)|(?:刚才|刚刚|之前)我?问[了过]?的?是?(?:什么|啥|哪|问题)"
)
RECALL = re.compile(r"刚才说|之前说|聊过|还记得")


def is_recall(text):
    return bool(LAST_QUESTION.search(text) or RECALL.search(text))


class CoordinatorAgent:
    def route(self, text, memory):
        for keyword, tool in COMMANDS.items():
            if text.startswith(keyword):
                return tool, text[len(keyword) :].lstrip(" ：:") or keyword
        if is_recall(text):
            return "recall", text
        if re.fullmatch("你好[啊吗！!？?]*|hi|hello|谢谢", text.lower()):
            return "chat", text
        if re.search("还有|继续|那呢|然后|具体点|怎么办呢", text) and memory["recent"]:
            text = memory["recent"][-2]["content"] + " " + text
        return "knowledge", text

    async def compose(self, route, query, memory, knowledge, sources, events, metrics):
        if route == "recall":
            prompts = [
                m["content"]
                for m in memory["recent"]
                if m["role"] == "user" and not is_recall(m["content"])
            ]
            if prompts:
                if LAST_QUESTION.search(query):
                    return "你上次问的是：" + prompts[-1], []
                return "之前你提到：" + "；".join(prompts), []
            if memory["summary"]:
                return "更早的对话摘录：" + memory["summary"], []
            return "当前会话还没有之前的问题。", []
        if route == "knowledge" and not sources:
            events.append("缺少依据")
            metrics["outcome"] = "no_evidence"
            return knowledge.answer([]), []
        skill = registry.match(query)
        if skill:
            events.append("技能 · " + skill["name"])
        if model.settings():
            start = perf_counter()
            metrics["model"] = model.label()
            try:
                result = await model.complete(
                    query, memory, [x["text"] for x in sources], skill, metrics=metrics
                )
                if result.strip() == "NO_EVIDENCE":
                    metrics["outcome"] = "insufficient"
                    events.append("缺少依据")
                    return knowledge.answer([]), []
                bound = bind_citations(result, sources)
                if bound is not None:
                    metrics["outcome"] = "generated"
                    events.append("模型生成 · " + metrics["model"])
                    return bound
                metrics["outcome"] = "invalid_citation"
                events.append("引用校验失败")
            except (
                httpx.HTTPError,
                ValueError,
                KeyError,
                IndexError,
                TypeError,
                AttributeError,
                TimeoutError,
            ) as exc:
                metrics["outcome"] = (
                    "timeout"
                    if isinstance(exc, (httpx.TimeoutException, TimeoutError))
                    else "model_error"
                )
                events.append("模型不可用")
            finally:
                metrics["ms"] = round((perf_counter() - start) * 1000)
        else:
            metrics["outcome"] = "offline"
        events.append("本地回答")
        if route == "chat":
            return (
                "你好，我是 MindBridge。想了解睡眠、压力管理，还是怎样向朋友寻求支持？",
                [],
            )
        return knowledge.answer(sources) + (
            "\n\n" + skill["body"] if skill else ""
        ), sources[:1]
