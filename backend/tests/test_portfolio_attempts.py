import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import httpx
import pytest

from app.llm import read_chat_config
from app.models import Message
from app.services import portfolio_attempts


def _ask(client, question):
    archive = client.post("/api/portfolios", json={"title": "课程", "categories": ["course"], "entries": [
        {"id": str(uuid4()), "kind": "material", "title": title, "content": body}
        for title, body in [("提交源码", "筛选男性并保留不少于 75 条的电影"),
                            ("调参实验结果", "1e-5 宏平均 F1 为 0.7658"), ("课堂参考", "评分前十")]
    ]}).json()
    question = client.post("/api/chat", json={"portfolio_id": archive["id"], "question": question}).json()
    return archive, question


def _route(turn):
    conv, msg = turn["conversation_id"], turn["message_id"]
    return f"/api/conversations/{conv}", f"/api/chat/{conv}/stream", f"/api/conversations/{conv}/messages/{msg}/retry"


@pytest.mark.parametrize("numbers,error", [([2], "model_runner_stopped"), ([1, 2, 3], "model_timeout")], ids=["N3", "S2"])
def test_failed_attempt_keeps_sources_and_retry_keeps_first(client, db, monkeypatch, numbers, error):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    requests = []

    def model(url, *, json, timeout):
        requests.append(json)
        if "tools" in json:
            return httpx.Response(200, json={"message": {"tool_calls": [{"function": {
                "name": "read_sources", "arguments": {"numbers": numbers}}}]}})
        if len(requests) == 2:
            if error == "model_timeout":
                raise httpx.ReadTimeout("provider-only debug token")
            return httpx.Response(500, json={"error": "model runner has unexpectedly stopped: provider-only debug token"})
        return httpx.Response(200, json={"message": {"content": "补充核对结果[1]。"}})

    monkeypatch.setattr(httpx, "post", model)
    archive, turn = _ask(client, "这次实验的结果是什么？")
    history, stream, retry = _route(turn)
    response = client.get(stream)
    assert "provider-only" not in response.text
    assert json.loads(response.text.splitlines()[-2])["type"] == "error"
    db.rollback()
    messages = client.get(history).json()["messages"]
    assert len(messages) == 1 and messages[0]["citations"] is None
    first, = messages[0]["attempts"]
    assert first["id"] == turn["attempt_id"] and first["finished_at"] and first["started_at"]
    assert (first["status"], first["stage"], first["error_code"]) == ("failed", "answer", error)
    assert [source["source_id"] for source in first["sources"]] == [archive["entries"][i-1]["id"] for i in numbers]
    assert [source["content"] for source in first["sources"]] == [archive["entries"][i-1]["content"] for i in numbers]
    assert client.get(history).json()["messages"][0]["attempts"] == [first]
    assert '"type": "state"' in client.get(stream).text
    db.rollback()
    assert len(requests) == 2

    payload = {"previous_attempt_id": first["id"]}
    new = client.post(retry, json=payload).json()["attempt_id"]
    assert new and new != first["id"]
    assert client.post(retry, json=payload).status_code == 409
    db.rollback()
    params = {"question_id": turn["message_id"], "attempt_id": new}
    assert '"type": "done"' in client.get(stream, params=params).text
    db.rollback()
    messages = client.get(history).json()["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[0]["attempts"][0] == first
    second = messages[0]["attempts"][1]
    assert (second["id"], second["status"], second["answer_id"]) == (new, "succeeded", messages[1]["id"])
    assert second["sources"] == messages[1]["citations"]
    assert client.post(retry, json={"previous_attempt_id": new}).status_code == 409
    assert '"type": "state"' in client.get(stream, params=params).text
    assert len(requests) == 4


def test_retry_confirms_changed_archive_and_model_without_losing_sources(client, db, monkeypatch):
    archive, turn = _ask(client, "复查课程报告")
    history, stream, retry = _route(turn)
    record = db.get(Message, turn["message_id"])
    old = record.citations[0][portfolio_attempts.KEY]
    expired = (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat()
    record.citations = [{portfolio_attempts.KEY: {**old, "created_at": expired}}]
    db.commit()
    first, = client.get(history).json()["messages"][0]["attempts"]
    assert first["status"] == "interrupted" and first["sources"] == []
    archive["overview"] = "补完档案概况"
    client.put(f"/api/portfolios/{archive['id']}", json=archive).raise_for_status()
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_MODEL", "after-review")
    expected = {"previous_attempt_id": first["id"]}

    conflict = client.post(retry, json=expected).json()["confirmation"]
    assert conflict["previous"]["archive_revision"] == 1 and conflict["current"]["archive_revision"] == 2
    assert conflict["previous"]["model"] == "mock" and conflict["current"]["model"] == "after-review"
    assert len(client.get(history).json()["messages"][0]["attempts"]) == 1
    monkeypatch.setenv("OLLAMA_MODEL", "latest-review")
    fresh = client.post(retry, json={**expected, "confirmed_context": conflict["current"]}).json()["confirmation"]
    assert fresh["current"]["model"] == "latest-review"
    new = client.post(retry, json={**expected, "confirmed_context": fresh["current"]}).json()["attempt_id"]
    monkeypatch.setenv("OLLAMA_MODEL", "changed-before-stream")
    assert '"type": "state"' in client.get(stream, params={"question_id": turn["message_id"], "attempt_id": new}).text
    db.rollback()
    attempts = client.get(history).json()["messages"][0]["attempts"]
    assert attempts[0]["id"] == first["id"] and attempts[0]["status"] == "interrupted"
    assert attempts[1]["id"] == new and attempts[1]["error_code"] == "context_changed"
    assert attempts[1]["sources"] == []


def test_claim_concurrency_and_late_result(client, db):
    archive, turn = _ask(client, "第一问")
    cid, question_id, attempt_id = turn["conversation_id"], turn["message_id"], UUID(turn["attempt_id"])
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(portfolio_attempts.claim, cid, question_id, attempt_id, read_chat_config()) for _ in range(2)]
    assert sum(result.result()[1] is not None for result in futures) == 1
    other = client.post("/api/chat", json={"portfolio_id": archive["id"], "question": "另一会话"}).json()
    assert client.post(f"/api/conversations/{other['conversation_id']}/messages/{question_id}/retry", json={}).status_code == 404
    db.rollback()
    client.post("/api/chat", json={"conversation_id": cid, "question": "第二问"}).raise_for_status()
    assert portfolio_attempts.finish(cid, question_id, attempt_id, answer="来迟的结果") is None
    rows = client.get(f"/api/conversations/{cid}").json()["messages"]
    assert [row["role"] for row in rows] == ["user", "user"]
    assert rows[0]["attempts"][0]["status"] == "interrupted"
    assert client.post(f"/api/conversations/{cid}/messages/{question_id}/retry",
                       json={"previous_attempt_id": str(attempt_id)}).status_code == 409
