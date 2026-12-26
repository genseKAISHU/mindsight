"""临时材料范围、停止竞争与显式入档。"""

import json
from uuid import UUID, uuid4

from app.services import agent_service, scoped_chat


class Recorder:
    def __init__(self):
        self.inputs = []

    def chat_brief(self, messages, limit):
        self.inputs.append(json.dumps(messages, ensure_ascii=False))
        return "records" if limit == 40 else "根据所读记录 [1]。"


def material(name, content):
    return {"id": str(uuid4()), "title": name, "content": content}


def test_scoped_history_stop_retry_and_archive(client, db, monkeypatch):
    model = Recorder()
    monkeypatch.setattr(scoped_chat, "get_llm", lambda **_: model)
    report = material("课程.md", "records：报告正文")
    code = material("课程.md", "records：仅源码中出现的标记")
    ask = "/api/chat"
    first = client.post(ask, json={"question": "查 records", "materials": [code]}).json()
    cid = first["conversation_id"]
    history = f"/api/conversations/{cid}"

    def saved():
        db.rollback()
        return client.get(history).json()["messages"]

    def run(turn, attempt):
        return agent_service.stream_agent_answer(cid, question_id=turn["message_id"], attempt_id=UUID(attempt))

    list(run(first, first["attempt_id"]))
    model.inputs.clear()
    turn = client.post(ask, json={"conversation_id": cid, "question": "仅查报告", "materials": [report]}).json()
    list(run(turn, turn["attempt_id"]))
    assert all("仅源码中出现的标记" not in item for item in model.inputs)
    assert saved()[-1]["citations"][0]["source_id"] == report["id"]
    assert client.post(ask, json={"conversation_id":cid, "question":"继续"}).status_code == 422
    turn = client.post(ask, json={"conversation_id":cid, "question":"查两份", "materials":[report,code]}).json()
    attempt = turn["attempt_id"]
    path = history + f"/messages/{turn['message_id']}"
    gen = run(turn, attempt)
    for frame in gen:
        if json.loads(frame)["name"] == "read_lines":
            break
    db.rollback()
    assert client.post(path + f"/attempts/{attempt}/stop").json()["status"] == "interrupted"
    original = saved()[-1]["attempts"][0]
    assert [s["source_id"] for s in original["sources"]] == [report["id"]]
    retry = client.post(path + "/retry", json={"previous_attempt_id": attempt}).json()["attempt_id"]
    assert client.post(path + "/retry", json={"previous_attempt_id": attempt}).status_code == 409
    db.rollback()
    list(run(turn,retry))
    assert not list(gen)
    db.rollback()
    stored = client.get(history).json()["messages"]
    assert stored[-2]["attempts"][0] == original
    assert [s["source_id"] for s in stored[-1]["citations"]] == [report["id"], code["id"]]
    doc = client.post("/api/portfolios", json={"title":"课程"}).json()
    save = path + f"/materials/{report['id']}/archive/{doc['id']}"
    assert client.post(save).json()["source_id"] == client.post(save).json()["source_id"]
    assert client.post(path + f"/materials/{uuid4()}/archive/{doc['id']}").status_code == 404
    assert client.delete(history + "/materials-session").status_code == 204
    assert client.get(history).status_code == 404
    entries = client.get(f"/api/portfolios/{doc['id']}").json()["entries"]
    assert [e["content"] for e in entries] == [report["content"]]
