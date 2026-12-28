"""用本机协议替身核对可选模型、每轮请求参数与重试隔离。"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from uuid import uuid4

import pytest

from app import config


@pytest.fixture
def local_service(monkeypatch):
    models = {"alpha": ["completion", "thinking", "tools"], "beta": ["completion"],
              "vectors": ["embedding"], "remote": ["completion", "tools"]}
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def reply(self, obj):
            body = json.dumps(obj).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            assert self.path == "/api/tags"
            self.reply({"models": [{"name": name} for name in models]})

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            name = data["model"]
            if self.path == "/api/show":
                self.reply({"capabilities": models[name], "details": {"family": "qwen35"},
                            "remote_host": "cloud" if name == "remote" else ""})
                return
            assert self.path == "/api/chat"
            requests.append(data)
            answer = {"content": "回复[1]"}
            if data.get("format", {}).get("type") == "array":
                answer = {"content": "[1]"}
            if data.get("tools"):
                answer = {"tool_calls": [{"function": {"name": "read_sources", "arguments": {"numbers": [1]}}}]}
            self.reply({"model": name, "done": True, "message": answer})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    monkeypatch.setattr(config, "OLLAMA_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    try:
        yield models, requests
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


def test_distinct_models_and_global_default(client, db, local_service):
    models, requests = local_service
    cid = None
    for model, think in (("alpha", False), ("beta", None)):
        body = {"conversation_id": cid, "question": "请回答", "tool_mode": "chat",
                "local_model": {"model": model, "think": think}}
        turn = client.post("/api/chat", json=body).json()
        cid = turn["conversation_id"]
        stream = client.get(f"/api/chat/{cid}/stream?question_id={turn['message_id']}")
        run = json.loads(stream.text.strip().splitlines()[-1])["run"]
        assert run["status"] == "ok"
        step, = run["steps"]
        assert step["reported_model"] == model and step["think"] is think
        assert requests[-1]["model"] == model
        assert ("think" in requests[-1]) == (think is not None)
        db.rollback()
    turn = client.post("/api/chat", json={"conversation_id": cid, "question": "默认", "tool_mode": "chat"}).json()
    frames = client.get(f"/api/chat/{cid}/stream?question_id={turn['message_id']}").text
    final = json.loads(frames.strip().splitlines()[-1])
    assert final["run"]["steps"][0]["name"] == "mock" and len(requests) == 2


def test_rejects_unsupported_or_missing_model(client, db, local_service):
    models, requests = local_service
    menu = {m["model"]: m for m in client.get("/api/chat/local-models").json()}
    assert menu["vectors"]["reason"] and menu["remote"]["reason"] and not menu["beta"]["think_values"]
    for model, think, mode in (("beta", False, "chat"), ("beta", None, "write"), ("vectors", None, "chat"),
                               ("unknown", None, "chat"), ("remote", None, "read")):
        assert client.post("/api/chat", json={"question": "测试", "tool_mode": mode,
                           "local_model": {"model": model, "think": think}}).status_code == 422
    body = {"question": "测试", "tool_mode": "chat", "local_model": {"model": "alpha", "think": True}}
    cid = client.post("/api/chat", json=body).json()["conversation_id"]
    del models["alpha"]
    assert "已不在本机" in client.get(f"/api/chat/{cid}/stream").text
    assert not requests
    models["alpha"] = ["completion", "thinking"]
    assert '"done"' in client.get(f"/api/chat/{cid}/stream").text
    assert requests[-1]["think"] is True
    db.rollback()
    q = client.get(f"/api/conversations/{cid}").json()["messages"][0]
    assert [r["status"] for r in q["runs"]] == ["failed", "ok"]


def test_attachment_uses_same_selection_for_search_and_answer(client, local_service):
    _, requests = local_service
    body = {"question": "材料写了什么", "local_model": {"model": "alpha", "think": True},
            "materials": [{"id": str(uuid4()), "title": "摘录", "content": "课程资料"}]}
    turn = client.post("/api/chat", json=body).json()
    path = f"/api/chat/{turn['conversation_id']}/stream?question_id={turn['message_id']}&attempt_id={turn['attempt_id']}"
    assert '"done"' in client.get(path).text
    assert len(requests) == 2 and all(r["model"] == "alpha" and r["think"] is True for r in requests)


def test_directory_and_archive_respect_selected_model(client, local_service):
    _, requests = local_service
    choice = {"model": "alpha", "think": False}
    page = {"local_model": choice, "question": "查报告", "branch": "课程", "names": ["报告"]}
    assert client.post("/api/chat-directory/choose", json=page).json()["choices"] == [1]
    entry = {"id": str(uuid4()), "kind": "note", "title": "实验", "content": "课程记录"}
    doc = client.post("/api/portfolios", json={"title": "课程", "entries": [entry]}).json()
    turn = client.post("/api/chat", json={"portfolio_id": doc["id"], "question": "记录了什么",
                                         "local_model": choice}).json()
    path = f"/api/chat/{turn['conversation_id']}/stream?question_id={turn['message_id']}&attempt_id={turn['attempt_id']}"
    assert '"done"' in client.get(path).text
    assert len(requests) == 3 and all(r["model"] == "alpha" and r["think"] is False for r in requests)
