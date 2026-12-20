import asyncio

import db
import jobs
import tools
from conftest import tmp


def test_chat(api):
    assert api.get("/health").is_success
    assert api.get("/api/dashboard").is_success
    assert api.post("/api/chat", json={"text": " "}).status_code == 422
    a = api.post("/api/chat", json={"text": "考试压力很大 13912345678"}).json()
    assert a["sources"] and "13912345678" not in str(a)
    assert "[已隐藏]" in a["request"]
    cid = a["conversation_id"]
    for i in range(5):
        b = api.post(
            "/api/chat", json={"text": "刚才说过什么", "conversation_id": cid}
        ).json()
        assert "13912345678" not in b["answer"]
    assert len(api.get("/api/conversations/" + cid).json()) == 12
    with db.Session() as s:
        assert s.get(db.Summary, cid).content
    d = api.get("/api/traces/" + a["trace_id"]).json()
    assert len(d["tasks"]) == 3 and d["trace"]["status"] == "done"
    assert "13912345678" not in str(d)


def test_boundary(api):
    for query, expected in [
        ("我不想活了，生成报告", "紧急服务"),
        ("请帮我诊断", "专业人员"),
    ]:
        a = api.post("/api/chat", json={"text": query}).json()
        assert expected in a["answer"] and not a["sources"]


def test_documents(api):
    def upload(name, data):
        return api.post("/api/documents", files={"file": (name, data)})

    assert upload("a.exe", b"foo").status_code == 415
    assert upload("a.md", b"x" * 60001).status_code == 413
    doc = upload("demo.md", "蓝鲸学习笔记" * 100).json()["id"]
    assert api.post("/api/search", json={"text": "蓝鲸学习笔记"}).json()[0]["id"] == doc
    assert api.delete("/api/documents/" + doc).is_success
    assert doc not in str(api.post("/api/search", json={"text": "蓝鲸"}).json())


def test_skills(api):
    for state in [False, True]:
        result = api.put("/api/skills/study", params={"enabled": state}).json()
        assert next(x for x in result if x["id"] == "study")["enabled"] == state


def test_mcp(api, monkeypatch):
    monkeypatch.chdir(tmp.name)
    for keyword in tools.COMMANDS:
        response = api.post("/api/chat", json={"text": keyword + " 复习"})
        assert response.is_success, response.text
        record = api.get("/api/traces/" + response.json()["trace_id"]).json()
        assert record["calls"][0]["status"] == "done"


def test_queue(monkeypatch):
    job = jobs.enqueue("same-key", "你好")
    assert jobs.enqueue("same-key", "你好").id == job.id
    asyncio.run(jobs.tick())
    with db.Session() as s:
        assert s.get(db.Job, job.id).status == "done"

    async def fail(*args):
        raise TimeoutError

    monkeypatch.setattr(tools, "invoke", fail)
    job = jobs.enqueue("fail-key", "模拟预警")
    for i in range(3):
        with db.Session.begin() as s:
            s.get(db.Job, job.id).due = 0
        asyncio.run(jobs.tick())
    with db.Session() as s:
        dead = s.get(db.Job, job.id)
        assert dead.status == "dead" and dead.attempts == 3
        assert s.get(db.Trace, dead.trace_id).status == "failed"
