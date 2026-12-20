import asyncio
import json

import db
import httpx
import memory
import model
import pytest
import rag
from agents import bind_citations
from runtime import MindBridgeAgentHarness


def test_search_comparison_and_refresh(api):
    data = {"text": "晚间少喝咖啡"}
    for mode in ("hybrid", "keyword", "vector"):
        r = api.post(f"/api/search?k=1&mode={mode}", json=data)
        assert r.is_success and len(r.json()) == 1
        first = r.json()[0]
        assert first["name"] == "睡眠习惯"
        assert first["eligible"]
        assert set(first["ranks"]) == (
            {"keyword", "vector"} if mode == "hybrid" else {mode}
        )
        assert (first["score"] is None) == (mode == "keyword")
    assert api.post("/api/search?mode=other", json=data).status_code == 422
    assert api.post("/api/search?k=11", json=data).status_code == 422
    docs = [rag.add("demo.md", "桔梗笔记 ZenKit") for _ in range(2)]
    try:
        found = [p for p in rag.search("ZenKit") if p["eligible"]]
        assert len(found) == 1 and found[0]["id"] in docs
        rag.remove(found[0]["id"])
        docs.remove(found[0]["id"])
        assert rag.search("ZenKit")[0]["id"] == docs[0]
    finally:
        for d in docs:
            rag.remove(d)
    assert not any(p["eligible"] for p in rag.search("ZenKit"))


def test_bind_and_reorder():
    assert bind_citations("先 [3] 再 [1][3]", ["a", "b", "c"]) == (
        "先 [1] 再 [2][1]",
        ["c", "a"],
    )
    assert bind_citations("你好", []) == ("你好", [])
    assert bind_citations("无依据 [1]", []) is None


@pytest.mark.parametrize(
    "text",
    [
        "未引用",
        "伪引用 [0]",
        "越界 [9]",
        "混合 [1][9]",
        "混合 [1][1,2]",
        "畸形 [1]【2】",
    ],
)
def test_invalid_citations(text):
    assert bind_citations(text, ["a", "b"]) is None


def test_ungrounded_reply_and_trace(api, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "fake")
    calls = []

    async def reply(self, url, headers, json):
        calls.append(json)
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "choices": [
                    {
                        "message": {
                            "content": "虚构回复 [99]",
                            "reasoning_content": "私密过程",
                        }
                    }
                ],
                "usage": {"total_tokens": 42},
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", reply)
    r = api.post("/api/chat", json={"text": "睡眠习惯"}).json()
    assert len(calls) == 1 and len(r["sources"]) == 1 and "[1]" in r["answer"]
    detail = api.get("/api/traces/" + r["trace_id"]).json()
    assert "私密过程" not in str(detail) and "虚构回复" not in str(detail)
    tasks = {t["agent"]: t["result"] for t in detail["tasks"]}
    assert tasks["CoordinatorAgent"]["generation"]["outcome"] == "invalid_citation"
    assert tasks["CoordinatorAgent"]["generation"]["total_tokens"] == 42
    assert tasks["KnowledgeAgent"]["passages"][0]["ranks"]["keyword"] == 1
    assert tasks["SafetyAgent"]["citations"] == 1
    history = api.get("/api/conversations/" + r["conversation_id"]).json()
    assert history[1]["origin"] == "引用校验失败"
    missing = api.post("/api/chat", json={"text": "阿尔卑斯山海拔"}).json()
    assert missing["sources"] == [] and "没有找到" in missing["answer"]
    assert len(calls) == 1


def test_model_can_abstain_even_when_keyword_matches(api, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "fake")

    async def abstain(text, context, evidence, *args, **kwargs):
        assert evidence
        return "NO_EVIDENCE"

    monkeypatch.setattr(model, "complete", abstain)
    r = api.post("/api/chat", json={"text": "如何学习吉他"}).json()
    assert r["origin"] == "缺少依据" and not r["sources"] and "没有找到" in r["answer"]
    detail = api.get("/api/traces/" + r["trace_id"]).json()
    plan = next(
        t["result"] for t in detail["tasks"] if t["agent"] == "CoordinatorAgent"
    )
    assert plan["generation"]["outcome"] == "insufficient"


def test_cache_after_commit_and_safe_history(api, monkeypatch):
    entries = {}

    class Cache:
        def get(self, key):
            return entries.get(key)

        def setex(self, key, ttl, value):
            with db.Session() as s:
                conv = s.get(db.Conversation, key.split(":")[2])
                assert conv.version == int(key.split(":")[3])
            assert ttl == 900
            entries[key] = value

    monkeypatch.setattr(memory, "cache", Cache())
    first = api.post("/api/chat", json={"text": "你好"}).json()
    cid = first["conversation_id"]

    def ask(question):
        data = api.post(
            "/api/chat", json={"text": question, "conversation_id": cid}
        ).json()
        tasks = api.get("/api/traces/" + data["trace_id"]).json()["tasks"]
        return next(
            t["result"]["memory"]["source"]
            for t in tasks
            if t["agent"] == "CoordinatorAgent"
        )

    assert ask("我想咨询用药") == "skipped"
    assert ask("考试压力大") == "redis"
    assert "用药" not in str([json.loads(x) for x in entries.values()])
    entries[f"mb:v2:{cid}:2"] = '{"recent":true}'
    assert ask("你好") == "sql"
    assert ask("你好") == "redis"
    for _ in range(3):
        ask("你好")
    current = json.loads(entries[f"mb:v2:{cid}:7"])
    entries.clear()
    with db.Session() as s:
        context = memory.MemoryManager().load(s, s.get(db.Conversation, cid))
    assert context.pop("source") == "sql"
    assert context == current and len(current["recent"]) == 8 and current["summary"]


def test_parallel_chats_preserve_same_conversation_order(monkeypatch):
    async def scenario():
        instance = MindBridgeAgentHarness()
        cid = (await instance.run("你好"))["conversation_id"]
        ready, release = asyncio.Event(), asyncio.Event()
        received = []

        async def slow(text, context, *args, **kwargs):
            received.append((text, [m["content"] for m in context["recent"]]))
            if text == "hi":
                ready.set()
                await release.wait()
            return "回复" + text

        monkeypatch.setenv("LLM_API_KEY", "fake")
        monkeypatch.setattr(model, "complete", slow)
        async with asyncio.timeout(8):
            first = asyncio.create_task(instance.run("hi", cid))
            await ready.wait()
            second = asyncio.create_task(instance.run("hello", cid))
            other = await instance.run("谢谢")
            assert other["conversation_id"] != cid and other["answer"] == "回复谢谢"
            assert [x[0] for x in received] == ["hi", "谢谢"]
            release.set()
            await asyncio.gather(first, second)
            assert received[-1][1][-2:] == ["hi", "回复hi"]
        with db.Session() as s:
            assert s.get(db.Conversation, cid).version == 3

    asyncio.run(scenario())
