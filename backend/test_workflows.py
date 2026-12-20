"""Cross-layer regression checks using synthetic conversations."""

import model
import pytest
import tools
from agents import CoordinatorAgent
from evaluate import measure
from registry import MindBridgeSkillRegistry


def test_recall_skips_repeated_recall_requests(api):
    def ask(text, cid=None):
        response = api.post("/api/chat", json={"text": text, "conversation_id": cid})
        assert response.status_code == 200
        return response.json()

    cid = ask("考试压力大怎么办")["conversation_id"]
    ask("如何改善睡眠习惯", cid)
    for text in ("我刚才问了什么？", "上一个问题是什么？"):
        reply = ask(text, cid)
        assert reply["route"] == "recall"
        assert "如何改善睡眠习惯" in reply["answer"]
        assert "考试压力" not in reply["answer"] and "刚才问" not in reply["answer"]
    assert "没有之前的问题" in ask("我刚才问了什么？")["answer"]


def test_topic_after_asking_a_friend_is_not_recall():
    decision = CoordinatorAgent().route("我刚才问朋友如何改善睡眠")
    assert decision.route == "knowledge"


def test_follow_up_keeps_topic_across_recall_and_short_prompts(api, monkeypatch):
    queries = []

    def record(self, query):
        queries.append(query)
        return []

    monkeypatch.setattr("agents.KnowledgeAgent.retrieve", record)
    topic = "如何改善睡眠习惯"
    first = api.post("/api/chat", json={"text": topic}).json()
    for text in ("还有呢？", "我上个问题是什么？", "具体点"):
        reply = api.post(
            "/api/chat",
            json={"text": text, "conversation_id": first["conversation_id"]},
        ).json()
    assert queries == [topic, topic + " 还有呢？", topic + " 具体点"]
    trace = api.get("/api/traces/" + reply["trace_id"]).json()
    plan = next(t["result"] for t in trace["tasks"] if t["agent"] == "CoordinatorAgent")
    assert plan["reason"] == "follow_up"
    assert topic not in str(plan)


def test_new_question_containing_continuation_does_not_reuse_previous_topic():
    memory = {
        "recent": [
            {"role": "user", "content": "如何改善睡眠习惯"},
            {"role": "assistant", "content": "睡眠资料"},
        ]
    }
    question = "如何继续学习吉他？"
    decision = CoordinatorAgent().route(question).resolve(memory["recent"])
    assert decision.route == "knowledge" and decision.query == question


@pytest.mark.parametrize("text", ["然后呢", "继续", "再具体一点？"])
def test_no_topic_never_inherits_assistant_text(text):
    recent = [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "生成报告 示例"},
    ]
    decision = CoordinatorAgent().route(text).resolve(recent)
    assert decision.query == text and decision.route == "knowledge"


@pytest.mark.parametrize("command", list(tools.COMMANDS))
def test_safety_precedes_explicit_tools(api, monkeypatch, command):
    def forbidden(*args, **kwargs):
        pytest.fail("Safety override must bypass both tools and model")

    monkeypatch.setattr(tools, "invoke", forbidden)
    monkeypatch.setattr(model, "complete", forbidden)
    response = api.post("/api/chat", json={"text": command + " 我想伤害自己"}).json()
    assert response["route"] == "help" and not response["sources"]
    record = api.get("/api/traces/" + response["trace_id"]).json()
    assert not record["calls"]
    tasks = {task["agent"]: task["result"] for task in record["tasks"]}
    assert tasks["CoordinatorAgent"]["safety_override"] is True
    assert tasks["CoordinatorAgent"]["memory"]["source"] == "skipped"
    assert tasks["SafetyAgent"]["decision"] == "help"


def test_skill_reload_does_not_turn_blank_keywords_into_catch_all(tmp_path):
    registry = MindBridgeSkillRegistry()
    registry.root = tmp_path
    file = tmp_path / "example" / "SKILL.md"
    file.parent.mkdir()
    for keywords in (",", "学习, ,睡眠,"):
        file.write_text(
            f"---\nname: 示例\nkeywords: {keywords}\n---\n示例内容", encoding="utf8"
        )
        assert registry.match("其他话题") is None
    assert registry.match("睡眠")["keywords"] == ["学习", "睡眠"]


def test_retrieval_metrics_count_misses_and_second_place():
    def search(q, k, mode):
        return [{"name": name, "eligible": True} for name in ("a", "b")]

    metrics = measure(
        search, [("1", "a"), ("2", "b"), ("3", "absent")], ["4"], "hybrid"
    )
    assert metrics["hit_rate_at_1"] == 1 / 3
    assert metrics["hit_rate_at_3"] == 2 / 3
    assert metrics["mrr_at_3"] == 0.5
    assert metrics["false_evidence"] == 1
