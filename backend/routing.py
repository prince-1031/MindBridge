"""Deterministic decisions over the current, redacted turn and bounded history."""

import re
from dataclasses import dataclass
from typing import Literal

LAST_QUESTION = re.compile(
    r"上一?个问题|上一?条(?:消息|提问)|(?:刚才|刚刚|之前)我?问[了过]?的?是?(?:什么|啥|哪|问题)"
)
RECALL = re.compile(r"刚才说|之前说|聊过|还记得")
GREETING = re.compile(r"你好[啊吗！!？?]*|hi|hello|谢谢[！!。]*", re.IGNORECASE)
# Only stand-alone prompts inherit the topic. A new question can contain “继续”.
FOLLOW_UP = re.compile(
    r"(?:还有(?:呢|吗|什么|其他(?:方法|建议)吗)?|继续(?:说|讲)?|那呢|然后呢?|"
    r"(?:再)?具体(?:一)?点|怎么办呢)[？?！!。…]*"
)

Reason = Literal["safety", "command", "recall", "greeting", "follow_up", "question"]


@dataclass(frozen=True)
class Decision:
    route: str
    query: str
    reason: Reason

    @property
    def needs_memory(self) -> bool:
        return self.reason not in ("safety", "command")

    def resolve(self, recent: list[dict[str, str]]) -> "Decision":
        """A previous question can supply context, never trigger a new action."""
        if self.reason != "question" or not FOLLOW_UP.fullmatch(self.query):
            return self
        for message in reversed(recent):
            if message["role"] != "user":
                continue
            topic = message["content"]
            if (
                is_recall(topic)
                or GREETING.fullmatch(topic)
                or FOLLOW_UP.fullmatch(topic)
            ):
                continue
            return Decision("knowledge", f"{topic} {self.query}", "follow_up")
        return self


def is_recall(text: str) -> bool:
    return bool(LAST_QUESTION.search(text) or RECALL.search(text))


def decide(text: str, signal: str | None, commands: dict[str, str]) -> Decision:
    if signal:
        return Decision(signal, text, "safety")
    for keyword, tool in commands.items():
        if text.startswith(keyword):
            return Decision(
                tool, text[len(keyword) :].lstrip(" ：:") or keyword, "command"
            )
    if is_recall(text):
        return Decision("recall", text, "recall")
    if GREETING.fullmatch(text):
        return Decision("chat", text, "greeting")
    return Decision("knowledge", text, "question")
