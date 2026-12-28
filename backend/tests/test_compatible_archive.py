import json
from threading import Thread
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from uuid import uuid4

import pytest

from app import config, llm
from app.services import settings_service


def test_compatible_tool_results_require_call_identity():
    from app.llm import LLMError
    from app.llm.openai_compat import OpenAICompatProvider

    messages = [{"role": "tool", "tool_call_id": "call_1", "name": "get_stats", "content": "{}"}]
    assert OpenAICompatProvider._wire_messages(messages) == [
        {"role": "tool", "tool_call_id": "call_1", "content": "{}"}]
    with pytest.raises(LLMError):
        OpenAICompatProvider._wire_messages([{"role": "tool", "content": "{}"}])


def test_compatible_authentication_failure_and_timeout_are_reported(monkeypatch):
    import httpx
    from app.llm import LLMError
    from app.llm.openai_compat import OpenAICompatProvider

    provider = OpenAICompatProvider(base_url="http://127.0.0.1/v1", api_key="synthetic", model="test")
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(401, request=httpx.Request("POST", "http://localhost")))
    with pytest.raises(LLMError, match="401"):
        provider.chat_complete([{"role": "user", "content": "hello"}])
    def timeout(*args, **kwargs):
        raise httpx.TimeoutException("timeout")
    monkeypatch.setattr(httpx, "post", timeout)
    with pytest.raises(LLMError, match="无法连接"):
        provider.chat_complete([{"role": "user", "content": "hello"}])


@pytest.mark.parametrize("address", ["localhost:1234/v1", "http://", "ftp://example.com", "https://host/v1#fragment", "http://["])
def test_invalid_compatible_endpoint_is_reported(address):
    from app.llm import LLMError
    from app.llm.openai_compat import OpenAICompatProvider
    provider = OpenAICompatProvider(base_url=address, api_key="synthetic", model="test")
    with pytest.raises(LLMError, match="接口地址无效"):
        provider.chat_complete([{"role": "user", "content": "hello"}])


def test_compatible_base_query_stays_after_endpoint():
    from app.llm.openai_compat import OpenAICompatProvider
    provider = OpenAICompatProvider(base_url="https://example.test/v1?api-version=1", api_key="synthetic", model="test")
    assert provider._chat_url() == "https://example.test/v1/chat/completions?api-version=1"
    assert provider._embed_url() == "https://example.test/v1/embeddings?api-version=1"


@pytest.fixture
def model_gateway():
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, self.headers.get("Authorization"), data))
            if data.get("stream"):
                body = b'data: {"choices":[{"delta":{"content":"online"}}]}\n\ndata: [DONE]\n\n'
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if data["model"] == "multi":
                tool_results = [m for m in data["messages"] if m.get("role") == "tool"]
                if len(tool_results) < 2:
                    index = len(tool_results)
                    name = "get_stats" if index == 0 else "unknown_tool"
                    message = {"content": None, "tool_calls": [{"id": f"call_{index}", "type": "function",
                               "function": {"name": name, "arguments": "{}"}}]}
                else:
                    message = {"content": "统计已读取，未知工具调用失败。"}
                body = json.dumps({"choices": [{"message": message}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if any(m.get("role") == "tool" for m in data["messages"]) and data["model"] != "roundtrip":
                message = {"content": "mindsight-probe-42"}
                body = json.dumps({"choices": [{"message": message}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if data["model"] == "roundtrip":
                if any(m.get("role") == "tool" for m in data["messages"]):
                    message = {"content": "已读取统计信息。"}
                else:
                    message = {"content": None, "tool_calls": [{"id": "call_stats", "type": "function",
                        "function": {"name": "get_stats", "arguments": "{}"}}]}
                body = json.dumps({"choices": [{"message": message}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if data.get("tools") and data["model"] != "text-only":
                name = data["tools"][0]["function"]["name"]
                message = {"content": None, "tool_calls": [{
                    "id": "call_sources", "type": "function",
                    "function": {"name": name, "arguments": '{"numbers":[1]}'},
                }]}
            else:
                message = {"content": "由我与队友共同负责设备联调[1]。"}
            body = json.dumps({"choices": [{"message": message}]}).encode()
            self.send_response(404 if self.path.endswith("/embeddings") else 200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1", requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.mark.parametrize("model", ["test", "text-only"])
def test_compatible_api_reads_and_persists_archive_sources(client, db, model_gateway, monkeypatch, model):
    endpoint, requests = model_gateway
    monkeypatch.setenv("LLM_PROVIDER", "openai_compat")
    monkeypatch.setattr(llm, "_instances", {})
    for name, value in {"OPENAI_BASE_URL": endpoint, "OPENAI_API_KEY": "synthetic", "OPENAI_MODEL": model}.items():
        monkeypatch.setattr(config, name, value)

    entry = {"id": str(uuid4()), "kind": "note", "title": "分工记录", "content": "本人和队友共同负责设备联调"}
    archive = client.post("/api/portfolios", json={"title": "比赛", "entries": [entry]}).json()
    cid = client.post("/api/chat", json={"portfolio_id": archive["id"], "question": "我做了什么？"}).json()["conversation_id"]

    events = [json.loads(line) for line in client.get(f"/api/chat/{cid}/stream").text.splitlines() if line]
    if model == "text-only":
        assert events[-1]["type"] == "error"
        assert len(requests) == 1
        db.rollback()
        assert [m["role"] for m in client.get(f"/api/conversations/{cid}").json()["messages"]] == ["user"]
        return
    assert events[-1]["type"] == "done"
    assert events[-1]["citations"][0]["source_id"] == entry["id"]
    assert len(requests) == 2
    calls = [step for step in events[-1]["run"]["steps"] if step["kind"] == "model"]
    assert [step["name"] for step in calls] == [model, model]
    assert all("input_tokens" not in step and "output_tokens" not in step for step in calls)
    assert all(path == "/v1/chat/completions" and key == "Bearer synthetic" for path, key, _ in requests)
    assert requests[0][2]["tools"][0]["function"]["name"] == "read_sources"
    assert "tools" not in requests[1][2]
    assert entry["content"] in requests[1][2]["messages"][-1]["content"]
    db.rollback()
    saved = client.get(f"/api/conversations/{cid}").json()["messages"][-1]
    assert saved["id"] == events[-1]["message_id"]
    assert saved["citations"] == events[-1]["citations"]


@pytest.mark.parametrize("model, expected", [("test", True), ("text-only", False)])
def test_compatible_probe_does_not_switch_live_model(client, model_gateway, monkeypatch, tmp_path, model, expected):
    endpoint, requests = model_gateway
    original = llm.get_llm()
    env_path = tmp_path / ".env"
    env_path.write_text("LLM_PROVIDER=mock\n", encoding="utf-8")
    monkeypatch.setattr(settings_service, "ENV_PATH", env_path)
    result = client.post("/api/settings/test", json={
        "provider": "openai_compat", "openai_base_url": endpoint,
        "openai_model": model, "openai_api_key": "temporary-key",
    }).json()
    assert [step["ok"] for step in result["steps"]] == [True, expected, expected, True, False]
    assert result["ok"] is expected
    assert all(key == "Bearer temporary-key" for _, key, _ in requests)
    assert llm.get_llm() is original
    assert env_path.read_text(encoding="utf-8") == "LLM_PROVIDER=mock\n"


def test_compatible_stream_rejects_interruption(monkeypatch):
    from app.llm import LLMError
    from app.llm.openai_compat import OpenAICompatProvider
    import httpx

    class Response:
        status_code = 200
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def iter_lines(self):
            yield 'data: {"choices":[{"delta":{"content":"部分"}}]}'

    monkeypatch.setattr(httpx, "stream", lambda *args, **kwargs: Response())
    provider = OpenAICompatProvider(base_url="http://localhost/v1", api_key="test", model="test")
    with pytest.raises(LLMError, match="提前结束"):
        list(provider.chat([{"role": "user", "content": "hello"}]))


def test_compatible_agent_roundtrip_sends_tool_identity(client, db, model_gateway, monkeypatch):
    endpoint, requests = model_gateway
    monkeypatch.setenv("LLM_PROVIDER", "openai_compat")
    monkeypatch.setattr(llm, "_instances", {})
    for name, value in {"OPENAI_BASE_URL": endpoint, "OPENAI_API_KEY": "synthetic",
                        "OPENAI_MODEL": "roundtrip"}.items():
        monkeypatch.setattr(config, name, value)
    cid = client.post("/api/chat", json={"question": "我的记录统计"}).json()["conversation_id"]
    events = [json.loads(line) for line in client.get(f"/api/chat/{cid}/stream").text.splitlines() if line]
    assert any(event["type"] == "tool" and event["name"] == "get_stats" for event in events)
    assert events[-1]["type"] == "done"
    calls = [payload for path, _, payload in requests if path.endswith("/chat/completions")
             and payload.get("model") == "roundtrip"]
    tool_message = next(m for m in calls[1]["messages"] if m["role"] == "tool")
    assert tool_message["tool_call_id"] == "call_stats"
    assert "total_cards" in tool_message["content"]
    db.rollback()
    history = client.get(f"/api/conversations/{cid}").json()["messages"]
    assert history[0]["tools"][0]["name"] == "get_stats"
    assert "卡片" in history[0]["tools"][0]["summary"]


def test_compatible_agent_multiple_rounds_and_tool_failure(client, db, model_gateway, monkeypatch):
    endpoint, requests = model_gateway
    monkeypatch.setenv("LLM_PROVIDER", "openai_compat")
    monkeypatch.setattr(llm, "_instances", {})
    for name, value in {"OPENAI_BASE_URL": endpoint, "OPENAI_API_KEY": "synthetic",
                        "OPENAI_MODEL": "multi"}.items():
        monkeypatch.setattr(config, name, value)
    cid = client.post("/api/chat", json={"question": "统计和未知工具"}).json()["conversation_id"]
    frames = [json.loads(line) for line in client.get(f"/api/chat/{cid}/stream").text.splitlines() if line]
    tools = [frame for frame in frames if frame["type"] == "tool"]
    assert [frame["name"] for frame in tools] == ["get_stats", "unknown_tool"]
    assert "执行失败" in tools[1]["summary"]
    assert frames[-1]["type"] == "done"
    calls = [payload for path, _, payload in requests if path.endswith("/chat/completions")]
    final = [message for message in calls[-1]["messages"] if message["role"] == "tool"]
    assert [message["tool_call_id"] for message in final] == ["call_0", "call_1"]
    assert "未知工具" in final[1]["content"]
    db.rollback()
    history = client.get(f"/api/conversations/{cid}").json()["messages"]
    assert "执行失败" in history[0]["tools"][1]["summary"]
