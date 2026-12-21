"""Use independent DB sessions and a fake wall clock, never sleep for a lease."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

import db
import job_store as store
import jobs
import runtime


@pytest.fixture
def clock(monkeypatch, tmp_path):
    engine = db.create_engine("sqlite:///" + (tmp_path / "queue.db").as_posix())
    db.Base.metadata.create_all(engine)
    session = db.sessionmaker(engine, expire_on_commit=False)
    for module in (store, jobs, runtime):
        monkeypatch.setattr(module, "Session", session)
    instant = [db.now() + 10000]
    monkeypatch.setattr(store, "now", lambda: instant[0])
    yield instant
    engine.dispose()


def test_parallel_submit_and_claim(clock):
    barrier = Barrier(6)

    def submit(_):
        barrier.wait()
        return jobs.enqueue("same-key", "你好").id

    def take(_):
        barrier.wait()
        return store.claim_next()

    with ThreadPoolExecutor(max_workers=6) as pool:
        ids = set(pool.map(submit, range(6)))
        claims = list(filter(None, pool.map(take, range(6))))
    assert len(ids) == len(claims) == 1
    assert claims[0].job_id in ids
    with pytest.raises(ValueError):
        jobs.enqueue("same-key", "其他内容")


def test_reclaim_fences_stale_worker_and_preserves_history(clock):
    jid = jobs.enqueue("lease-test", "你好").id
    first = store.claim_next()
    store.recover_startup()
    assert store.claim_next() is None
    clock[0] = first.deadline
    assert store.recover_expired() == 1
    assert store.claim_next() is None
    clock[0] += 2000
    second = store.claim_next()
    assert second.number == 2
    assert not store.fail(jid, first.number, "failed")
    with pytest.raises(store.LostClaim), store.Session.begin() as session:
        store.complete(session, first)
    asyncio.run(runtime.harness.run(second.prompt, claim=second))
    view = jobs.views(jid)[0]
    assert view.status == "done" and view.trace_id == view.history[-1].trace_id
    assert [a.outcome for a in view.history] == ["expired", "done"]
    assert not store.fail(jid, second.number, "timeout")


def test_failure_after_ack_rolls_back_ack_and_reply(clock, monkeypatch):
    jid = jobs.enqueue("commit-test", "你好").id
    original = store.complete

    def fail_after_ack(session, claim):
        original(session, claim)
        raise RuntimeError("private error context")

    monkeypatch.setattr(store, "complete", fail_after_ack)
    asyncio.run(jobs.tick())
    view = jobs.views(jid)[0]
    assert view.status == "queued" and view.history[0].outcome == "failed"
    assert "private" not in view.model_dump_json()
    with store.Session() as session:
        assert session.query(db.Message).filter_by(role="assistant").count() == 0
        assert session.get(db.Trace, view.trace_id).status == "failed"


def test_retry_terminal_state_has_no_duplicate_trace(clock, monkeypatch):
    jid = jobs.enqueue("terminal-test", "模拟预警 示例").id
    keys = []

    async def unavailable(name, key, text):
        keys.append(key)
        raise TimeoutError

    monkeypatch.setattr(runtime.tools, "invoke", unavailable)
    for _ in range(store.MAX_ATTEMPTS):
        asyncio.run(jobs.tick())
        clock[0] += 10000
    asyncio.run(jobs.tick())
    view = jobs.views(jid)[0]
    assert view.status == "dead" and keys == [jid] * store.MAX_ATTEMPTS
    assert len({a.trace_id for a in view.history}) == store.MAX_ATTEMPTS
    assert all(a.outcome == "failed" and a.finished for a in view.history)


def test_job_api_omits_internal_key_and_is_idempotent(clock, api):
    payload = {"key": "request-key", "text": "你好"}
    created = api.post("/api/jobs", json=payload)
    assert created.status_code == 202
    jid = created.json()["id"]
    assert api.post("/api/jobs", json=payload).json()["id"] == jid
    item = api.get("/api/jobs/" + jid).json()
    assert "history" in item and "key_hash" not in item
    assert "key_hash" not in api.get("/api/jobs").json()[0]
    assert api.get("/api/jobs/" + "a" * 32).status_code == 404
