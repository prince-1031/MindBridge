import asyncio

import httpx
import memory
from agents import CoordinatorAgent, KnowledgeAgent, SafetyAgent


def test_model_request(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "dummy-test")
    monkeypatch.setenv("LLM_MODEL", "deepseek-flash")
    url = "https://api.deepseek.com/chat/completions"
    monkeypatch.setenv("LLM_URL", url)

    async def respond(client, endpoint, headers, json):
        assert endpoint == url
        assert headers["Authorization"] == "Bearer dummy-test"
        assert json["model"] == "deepseek-flash"
        assert (
            "测试资料" in json["messages"][-1]["content"]
            and "[1]" in json["messages"][-1]["content"]
        )
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "choices": [
                    {
                        "message": {
                            "content": "测试回答 [1]",
                            "reasoning_content": "不要展示",
                        }
                    }
                ],
                "usage": {"total_tokens": 123},
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", respond)
    events = []
    metrics = {}

    async def answer():
        return await CoordinatorAgent().compose(
            "knowledge",
            "测试问题",
            dict(recent=[], summary=""),
            KnowledgeAgent(),
            [dict(text="测试资料")],
            events,
            metrics,
        )

    assert asyncio.run(answer()) == ("测试回答 [1]", [dict(text="测试资料")])
    assert metrics["total_tokens"] == 123 and metrics["outcome"] == "generated"
    assert events == ["模型生成 · deepseek-flash"]

    async def fail(*args, **kwargs):
        raise httpx.ReadTimeout("test")

    monkeypatch.setattr(httpx.AsyncClient, "post", fail)
    assert "测试资料" in asyncio.run(answer())[0] and "模型不可用" in events
    assert metrics["outcome"] == "timeout"
    assert "专业人员" in SafetyAgent().review("你患有某种疾病", "knowledge")


def test_redis_outage(monkeypatch):
    class BrokenCache:
        def get(self, *args):
            raise memory.RedisError()

        def setex(self, *args):
            raise memory.RedisError()

    monkeypatch.setattr(memory, "cache", BrokenCache())
    import db
    from runtime import harness

    first = asyncio.run(harness.run("你好"))
    with db.Session() as s:
        conv = s.get(db.Conversation, first["conversation_id"])
        assert memory.MemoryManager().load(s, conv)["recent"][0]["content"] == "你好"
