import json
import os

from db import Message, Session, Summary, Trace
from redis import Redis, RedisError

cache = (
    Redis.from_url(os.environ["REDIS_URL"], socket_connect_timeout=1, socket_timeout=1)
    if os.getenv("REDIS_URL")
    else None
)


def history(s, cid):
    return (
        s.query(Message)
        .join(Trace)
        .filter(Trace.conversation_id == cid, Trace.status == "done")
    )


CONTEXT_ROUTES = ("chat", "knowledge", "recall")


def key(conv):
    return f"mb:v2:{conv.id}:{conv.version}"


def valid_context(value):
    if (
        not isinstance(value, dict)
        or not isinstance(value.get("summary"), str)
        or len(value["summary"]) > 600
    ):
        return False
    recent = value.get("recent")
    return (
        isinstance(recent, list)
        and len(recent) <= 8
        and len(recent) % 2 == 0
        and all(
            isinstance(m, dict)
            and set(m) == {"role", "content"}
            and m["role"] == ("user", "assistant")[i % 2]
            and isinstance(m["content"], str)
            and len(m["content"]) <= 500
            for i, m in enumerate(recent)
        )
    )


class MemoryManager:
    def read(self, conv):
        # One thread owns the entire SQL session, including its close.
        with Session() as s:
            return self.load(s, conv)

    def load(self, s, conv):
        if cache and conv.version:
            try:
                raw = cache.get(key(conv))
                context = json.loads(raw) if raw else None
                if valid_context(context):
                    return {**context, "source": "redis"}
            except (RedisError, ValueError, TypeError):
                pass
        summary = s.get(Summary, conv.id)
        recent = (
            history(s, conv.id)
            .filter(Trace.route.in_(CONTEXT_ROUTES))
            .order_by(Message.id.desc())
            .limit(8)
            .all()
        )
        return dict(
            summary=summary.content if summary else "",
            recent=[
                dict(role=m.role, content=m.content[:500]) for m in reversed(recent)
            ],
            source="sql",
        )

    def advance(self, s, conv, context, text, answer):
        """Build the next bounded context from committed history plus this pair."""
        conv.version += 1
        messages = [
            *context["recent"],
            dict(role="user", content=text[:500]),
            dict(role="assistant", content=answer[:500]),
        ]
        summary = context["summary"]
        if len(messages) > 8:
            tail = " ".join(m["content"][:60] for m in messages[:-8])
            summary = (summary + " / " + tail)[-600:]
            s.merge(Summary(conversation_id=conv.id, content=summary))
        return dict(summary=summary, recent=messages[-8:])

    def publish(self, conv, context):
        # Publish only after SQL commit. A cache outage cannot undo a turn.
        if cache:
            try:
                cache.setex(key(conv), 900, json.dumps(context))
            except RedisError:
                pass
