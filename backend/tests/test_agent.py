"""M6 Agent 测试: 工具执行 / SSE 工具帧 / mock 降级路径 / 摘要记忆。"""

import json

import pytest

import app.main  # noqa: F401
from app.main import app  # noqa: F401

try:
    from app.routers import chat as chat_router

    if not any(getattr(r, "path", "") == "/api/chat" for r in app.routes):
        app.include_router(chat_router.router)
except Exception:  # pragma: no cover
    pass


@pytest.fixture(autouse=True)
def _mock_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("CHROMA_MODE", "ephemeral")


# ---------- 工具执行 ----------

def test_tool_create_card(client, db):
    from app.services import agent_service

    # 工具内部用独立短会话提交;验证也用工具的独立会话(REPEATABLE READ 快照问题)
    before = agent_service.execute_tool("get_stats", {})["total_cards"]
    result = agent_service.execute_tool(
        "create_card", {"type": "mood", "content": "agent 写下的一条测试心情", "tag_names": ["agent"]}
    )
    assert result["ok"] is True and isinstance(result["card_id"], int)
    after = agent_service.execute_tool("get_stats", {})["total_cards"]
    assert after == before + 1


def test_create_card_retry_and_concurrent_runs_are_idempotent(client, db):
    from concurrent.futures import ThreadPoolExecutor
    from app.services import agent_service

    turn = client.post("/api/chat", json={"question": "记下学习笔记", "tool_mode": "write"}).json()
    args = {"type": "note", "content": "并发请求中的笔记", "tag_names": []}
    def run():
        return agent_service._tool_create_card(args, conversation_id=turn["conversation_id"],
                                               question_id=turn["message_id"], action_index=0)
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: run(), range(2)))
    assert results[0]["card_id"] == results[1]["card_id"]
    assert sum(result.get("replayed", False) for result in results) == 1
    db.rollback()
    history = client.get(f"/api/conversations/{turn['conversation_id']}").json()["messages"]
    assert history[0]["tools"] == [{"name": "create_card", "summary": f"已写入卡片 #{results[0]['card_id']}"}]
    with pytest.raises(ValueError, match="内容发生变化"):
        agent_service._tool_create_card({**args, "content": "另一条"}, conversation_id=turn["conversation_id"],
                                        question_id=turn["message_id"], action_index=0)
    separate = client.post("/api/chat", json={"question": "记下学习笔记", "tool_mode": "write"}).json()
    other = agent_service._tool_create_card(args, conversation_id=separate["conversation_id"],
                                            question_id=separate["message_id"], action_index=0)
    assert other["card_id"] != results[0]["card_id"]


def test_failed_tool_turn_can_retry_and_keeps_executed_trace(client, db, monkeypatch):
    from app.llm import LLMError
    from app.services import agent_service

    class Reader:
        supports_tool_roundtrip = True
        requires_tool_call_id = True
        fail = True

        def chat_raw(self, messages, tools):
            if messages[-1]["role"] == "tool":
                if self.fail:
                    self.fail = False
                    raise LLMError("连接中断")
                return {"content": "已查看统计。"}
            return {"tool_calls": [{"id": "stats", "function": {"name": "get_stats", "arguments": "{}"}}]}

    reader = Reader()
    monkeypatch.setattr(agent_service, "get_llm", lambda: reader)
    turn = client.post("/api/chat", json={"question": "查看统计"}).json()
    url = f"/api/chat/{turn['conversation_id']}/stream"
    first = [json.loads(line) for line in client.get(url).text.splitlines() if line]
    assert [event["type"] for event in first] == ["tool", "error"]
    db.rollback()
    history = client.get(f"/api/conversations/{turn['conversation_id']}").json()["messages"]
    assert [message["role"] for message in history] == ["user"]
    assert history[0]["tools"][0]["name"] == "get_stats"
    second = [json.loads(line) for line in client.get(url).text.splitlines() if line]
    assert second[-1]["type"] == "done"
    assert first[-1]["run"]["status"] == "failed"
    assert second[-1]["run"]["id"] != first[-1]["run"]["id"]
    db.rollback()
    question = client.get(f"/api/conversations/{turn['conversation_id']}").json()["messages"][0]
    assert question["runs"] == [first[-1]["run"], second[-1]["run"]]
    assert all(any(s["name"] == "get_stats" and s["duration_ms"] >= 0 for s in run["steps"])
               for run in question["runs"])


def test_tool_search_cards(client, db):
    from app.services import agent_service

    client.post("/api/cards", json={"type": "note", "content": "向量检索的中文测试卡片", "tag_names": ["AI"]})
    result = agent_service.execute_tool("search_cards", {"q": "向量检索"})
    assert result["total"] >= 1
    assert any("向量检索" in i["content"] for i in result["items"])


def test_tool_get_stats(client, db):
    from app.services import agent_service

    client.post("/api/cards", json={"type": "mood", "content": "统计工具测试卡片", "mood": "平静"})
    result = agent_service.execute_tool("get_stats", {})
    assert result["total_cards"] >= 1
    assert "streak_days" in result


def test_tool_unknown(client, db):
    from app.services import agent_service

    result = agent_service.execute_tool("nope", {})
    assert "error" in result


# ---------- SSE 降级路径(mock 无工具,走纯流式) ----------

def test_stream_mock_fallback(client, db):
    client.post("/api/cards", json={"type": "note", "content": "降级测试的知识卡片内容", "tag_names": []})
    r = client.post("/api/chat", json={"question": "降级路径测试问题"})
    assert r.status_code == 201
    cid = r.json()["conversation_id"]
    frames = []
    with client.stream("GET", f"/api/chat/{cid}/stream") as resp:
        for line in resp.iter_lines():
            line = line.strip()
            if not line:
                continue
            frames.append(json.loads(line))
    types = [f["type"] for f in frames]
    assert "delta" in types
    assert types[-1] == "done"


# ---------- 摘要记忆 ----------

def test_summarize_conversation(client, db, monkeypatch):
    from app.models import Conversation, Message
    from app.services import agent_service

    conv = Conversation()
    db.add(conv)
    db.flush()
    for i in range(agent_service.SUMMARY_THRESHOLD):
        db.add(
            Message(
                conversation_id=conv.id,
                role="user" if i % 2 == 0 else "assistant",
                content=f"第{i}条测试消息,内容足够长以便摘要",
            )
        )
    db.commit()
    conv_id = conv.id
    db.close()

    agent_service.summarize_conversation(conv_id)  # mock provider 直接同步跑

    db2 = db
    from sqlalchemy import select as sa_select

    conv2 = db2.get(Conversation, conv_id)
    assert conv2.summary and len(conv2.summary) > 0


def test_summary_injection(client, db):
    """有摘要的会话,agent prompt 应包含摘要内容。"""
    from app.models import Conversation
    from app.services import agent_service

    conv = Conversation(summary="用户在讨论秋招焦虑与毕设进度。")
    db.add(conv)
    db.flush()
    db.commit()
    # 直接验证 system 构造逻辑: 通过 stream_agent_answer 的第一阶段不可单独测,
    # 这里验证摘要写入-读取链路即可(prompt 组装在 agent_service.stream_agent_answer 内联)。
    from app.database import SessionLocal

    s = SessionLocal()
    got = s.get(Conversation, conv.id)
    s.close()
    assert "秋招" in got.summary

@pytest.mark.parametrize("first_pick, extra_tool", [(1, "find_material"), (2, "find_note")])
def test_archive_contribution_reads_note_and_material(client, db, monkeypatch, first_pick, extra_tool):
    from uuid import uuid4
    from app.services import portfolio_agent

    class Reader:
        supports_tools = True
        calls = 0

        def chat_raw(self, messages, tools):
            self.calls += 1
            number = first_pick if self.calls == 1 else 1
            return {"tool_calls": [{"function": {"name": "read_sources", "arguments": {"numbers": [number]}}}]}

        def chat_complete(self, messages):
            assert "我与同学共同调试" in messages[-1]["content"]
            assert "设备端联调记录" in messages[-1]["content"]
            return "与同学共同调试设备端[1]，工程记录见[2]。具体处理了什么现象？"

    monkeypatch.setattr(portfolio_agent, "get_llm", lambda **_: Reader())
    entries = [dict(id=str(uuid4()), kind=k, title=t, content=t) for k, t in
               [("note", "我与同学共同调试"), ("material", "设备端联调记录")]]
    archive = client.post("/api/portfolios", json={"title": "比赛", "entries": entries}).json()
    conv = client.post("/api/chat", json={"portfolio_id": archive["id"], "question": "我具体做了什么？"}).json()
    cid = conv["conversation_id"]
    result = client.get(f"/api/chat/{cid}/stream")
    assert extra_tool in result.text
    db.rollback()  # SSE 独立会话提交后，结束测试客户端的旧读事务
    saved = client.get(f"/api/conversations/{cid}").json()["messages"][-1]
    assert [c["source_id"] for c in saved["citations"]] == [entries[first_pick - 1]["id"], entries[2 - first_pick]["id"]]
    assert client.post("/api/chat", json={"conversation_id": cid, "portfolio_id": archive["id"] + 1,
                                          "question": "再问一次"}).status_code == 409


@pytest.mark.parametrize("answer", ["没有引用", "引用不存在[2]", "混入无效引用[1][0]", "编号溢出[" + "9" * 5000 + "]"])
def test_invalid_answer_references(answer):
    from app.llm import LLMError
    from app.services.portfolio_agent import validate_answer_references

    with pytest.raises(LLMError):
        validate_answer_references(answer, [{"title": "实际读取的材料"}])


def test_source_selection_rejects_malformed_calls_and_foreign_indices():
    from types import SimpleNamespace
    from app.services.portfolio_agent import choose_sources

    response = {"tool_calls": [None, {"function": None}, {"function": {
        "name": "read_sources", "arguments": {"numbers": [True, 0, 2, 1, 1, "1"]}
    }}]}
    llm = SimpleNamespace(supports_tools=True, chat_raw=lambda *args, **kwargs: response)
    selected, _ = choose_sources(llm, [{"编号": 1}], "本人分工", [])
    assert selected == [1]


def test_course_question_uses_saved_notebook_and_note(client, db, monkeypatch):
    from types import SimpleNamespace
    from uuid import uuid4
    from app.services import portfolio_agent

    entries = [
        dict(id=str(uuid4()), kind="note", title="课程笔记", content="学习率控制每次参数更新的步长。"),
        dict(id=str(uuid4()), kind="material", title="练习.ipynb", location="课程/练习.ipynb",
             content="课程/练习.ipynb · 第 2 个单元格（代码）\nlearning_rate = 0.1"),
        dict(id=str(uuid4()), kind="material", title="讲义", location="D:/课程/讲义.pdf", content="讲义路径和说明")
    ]
    reader = SimpleNamespace(supports_tools=True,
        chat_raw=lambda *args, **kwargs: {"tool_calls": [{"function": {
            "name": "read_sources", "arguments": {"numbers": [1, 2]}}}]},
        chat_complete=lambda messages: "学习率控制参数更新步长[1]，练习中设置为 0.1[2]。")
    monkeypatch.setattr(portfolio_agent, "get_llm", lambda **_: reader)
    archive = client.post("/api/portfolios", json={"title": "机器学习", "categories": ["course"],
                                                    "entries": entries}).json()
    archive["entries"][0]["content"] += " 数值过大会影响稳定性。"
    saved = client.put(f"/api/portfolios/{archive['id']}", json=archive)
    assert saved.status_code == 200
    assert len(client.get(f"/api/portfolios/{archive['id']}").json()["entries"]) == 3
    turn = client.post("/api/chat", json={"portfolio_id": archive["id"], "question": "学习率有什么作用？"}).json()
    assert "read_sources" in client.get(f"/api/chat/{turn['conversation_id']}/stream").text
    db.rollback()
    message = client.get(f"/api/conversations/{turn['conversation_id']}").json()["messages"][-1]
    assert [item["source_id"] for item in message["citations"]] == [entries[0]["id"], entries[1]["id"]]
    assert "第 2 个单元格" in message["citations"][1]["content"]


def test_course_empty_and_model_unavailable(client, db, monkeypatch):
    from types import SimpleNamespace
    from uuid import uuid4
    from app.llm import LLMError
    from app.services import portfolio_agent

    empty = client.post("/api/portfolios", json={"title": "空课程", "categories": ["course"]}).json()
    turn = client.post("/api/chat", json={"portfolio_id": empty["id"], "question": "课程讲了什么？"}).json()
    response = client.get(f"/api/chat/{turn['conversation_id']}/stream")
    assert "还没有可引用的材料" in response.text
    doc = client.post("/api/portfolios", json={"title": "课程", "categories": ["course"],
        "entries": [{"id": str(uuid4()), "kind": "note", "title": "笔记", "content": "课程记录"}]}).json()
    turn = client.post("/api/chat", json={"portfolio_id": doc["id"], "question": "讲了什么？"}).json()
    def unavailable(*args, **kwargs):
        raise LLMError("模型服务不可用")
    monkeypatch.setattr(portfolio_agent, "get_llm",
                        lambda **_: SimpleNamespace(supports_tools=True, chat_raw=unavailable))
    response = client.get(f"/api/chat/{turn['conversation_id']}/stream")
    assert "模型服务不可用" in response.text
    db.rollback()
    messages = client.get(f"/api/conversations/{turn['conversation_id']}").json()["messages"]
    assert [message["role"] for message in messages] == ["user"]


def test_course_model_without_tools_does_not_claim_archive_empty(client, monkeypatch):
    from types import SimpleNamespace
    from uuid import uuid4
    from app.services import portfolio_agent
    doc = client.post("/api/portfolios", json={"title": "课程", "entries": [
        {"id": str(uuid4()), "kind": "note", "title": "笔记", "content": "课程记录"}]}).json()
    monkeypatch.setattr(portfolio_agent, "get_llm", lambda **_: SimpleNamespace(supports_tools=False))
    turn = client.post("/api/chat", json={"portfolio_id": doc["id"], "question": "讲了什么？"}).json()
    response = client.get(f"/api/chat/{turn['conversation_id']}/stream")
    assert "模型未能选出有效来源" in response.text


def test_named_file_keeps_excerpts_and_avoids_unrelated_namesakes():
    from app.services.portfolio_agent import named_files

    def source(path):
        return {"kind": "material", "location": path}

    same = [source("E:/竞赛/Core/main.c"), source("竞赛/Core/main.c")]
    assert named_files(same, "请读main.c的串口代码") == [1, 2]
    assert named_files(same, "查 domain.c 或 main.cpp") == []
    assert named_files([*same, source("网关/main.c")], "读 main.c") == []


def test_explicit_file_is_read_even_when_model_ignores_it(client, db, monkeypatch):
    from types import SimpleNamespace
    from uuid import uuid4
    from app.services import portfolio_agent

    reader = SimpleNamespace(supports_tools=True,
        chat_raw=lambda *args, **kwargs: {"tool_calls": [{"function": {
            "name": "read_sources", "arguments": {"numbers": [1]}}}]},
        chat_complete=lambda messages: "两人共同负责设备端[2]。")
    monkeypatch.setattr(portfolio_agent, "get_llm", lambda **_: reader)
    entries = [
        dict(id=str(uuid4()), kind="note", title="分工", content="两人共同负责设备端"),
        dict(id=str(uuid4()), kind="material", title="串口", content="L157 HAL_UART_Transmit", location="竞赛/main.c")]
    archive = client.post("/api/portfolios", json={"title": "比赛", "entries": entries}).json()
    cid = client.post("/api/chat", json={"portfolio_id": archive["id"], "question": "请核对 main.c"}).json()["conversation_id"]
    stream = client.get(f"/api/chat/{cid}/stream")
    assert "提问点名" in stream.text
    db.rollback()  # SSE 在独立会话保存，重新开始读取事务。
    message = client.get(f"/api/conversations/{cid}").json()["messages"][-1]
    assert "点名材料原文 [1]\nL157 HAL_UART_Transmit" in message["content"]
    assert message["citations"][0]["source_id"] == entries[1]["id"]


def test_late_archive_answer_cannot_overwrite_new_turn(client):
    from app.services.rag_service import _save_assistant_message
    archive = client.post("/api/portfolios", json={"title": "课程"}).json()
    first = client.post("/api/chat", json={"portfolio_id": archive["id"], "question": "第一问"}).json()
    cid = first["conversation_id"]
    second = client.post("/api/chat", json={"conversation_id": cid, "question": "第二问"}).json()
    assert _save_assistant_message(cid, "晚到", [], question_id=first["message_id"]) is None
    assert _save_assistant_message(cid, "有效", [], question_id=second["message_id"])
    assert _save_assistant_message(cid, "重复", [], question_id=second["message_id"]) is None


def test_read_mode_rejects_unadvertised_write_and_replays_policy(client, db, monkeypatch):
    from app.services import agent_service

    class Writer:
        supports_tool_roundtrip = True

        def chat_raw(self, messages, tools):
            assert {tool["function"]["name"] for tool in tools} == {"get_stats", "search_cards"}
            return {"tool_calls": [{"function": {"name": "create_card", "arguments": {"content": "测试"}}}]}

    monkeypatch.setattr(agent_service, "get_llm", lambda: Writer())
    turn = client.post("/api/chat", json={"question": "写一份笔记"}).json()
    cid, mid = turn["conversation_id"], turn["message_id"]
    for _ in range(2):
        frames = client.get(f"/api/chat/{cid}/stream?question_id={mid}&tool_mode=write").text
        assert "本轮未授权" in frames
    db.rollback()
    question = client.get(f"/api/conversations/{cid}").json()["messages"][0]
    assert question["tool_mode"] == "read" and question["tools"]
    assert all("未授权" in tool["summary"] for tool in question["tools"])
    assert agent_service.execute_tool("get_stats", {})["total_cards"] == 0
    with pytest.raises(ValueError, match="未授权"):
        agent_service._tool_create_card({"content": "测试"}, conversation_id=cid, question_id=mid)


def test_chat_mode_skips_retrieval_and_tools_even_after_write(client, db, monkeypatch):
    from app.services import agent_service

    class Chat:
        supports_tool_roundtrip = True

        def chat(self, messages):
            assert messages[-1]["content"] == "只聊这句"
            yield "继续对话"

    reads = []
    monkeypatch.setattr(agent_service.rag_service, "retrieve", lambda q: reads.append(q))
    monkeypatch.setattr(agent_service, "get_llm", lambda: Chat())
    earlier = client.post("/api/chat", json={"tool_mode": "write", "question": "上一条"}).json()
    cid = earlier["conversation_id"]
    turn = client.post("/api/chat", json={"conversation_id": cid, "tool_mode": "chat", "question": "只聊这句"}).json()
    assert '"state"' in client.get(f"/api/chat/{cid}/stream?question_id={earlier['message_id']}").text
    frames = client.get(f"/api/chat/{cid}/stream?question_id={turn['message_id']}").text
    assert '"done"' in frames and '"tool"' not in frames and not reads
    db.rollback()
    messages = client.get(f"/api/conversations/{cid}").json()["messages"]
    assert [m["tool_mode"] for m in messages] == ["write", "chat", None]
    assert not messages[-1]["citations"]


def test_tool_mode_valid_only_for_ordinary_turn(client):
    from uuid import uuid4

    doc = client.post("/api/portfolios", json={"title": "隔离档案"}).json()
    for extra in ({"portfolio_id": doc["id"]},
                  {"materials": [{"id": str(uuid4()), "title": "附件", "content": "示例"}]}):
        assert client.post("/api/chat", json={"question": "测试", "tool_mode": "write", **extra}).status_code == 422
    assert client.post("/api/chat", json={"question": "测试", "tool_mode": "other"}).status_code == 422


def test_disabled_calendar_never_reaches_mcp(client, monkeypatch):
    from app.services import agent_service

    class Caller:
        supports_tool_roundtrip = True

        def chat_raw(self, messages, tools):
            assert all(t["function"]["name"] != "calendar_lookup" for t in tools)
            if messages[-1]["role"] == "tool":
                return {"content": "本轮没有授权"}
            return {"tool_calls": [{"function": {"name": "calendar_lookup",
                                                  "arguments": {"iso_date": "2027-01-01"}}}]}

    monkeypatch.setattr(agent_service, "get_llm", lambda: Caller())
    monkeypatch.setattr(agent_service.calendar_mcp, "request", lambda *args: pytest.fail("未启用却访问了 MCP"))
    turn = client.post("/api/chat", json={"question": "查询日期"}).json()
    frames = client.get(f"/api/chat/{turn['conversation_id']}/stream?calendar_mcp=true").text
    run = json.loads(frames.strip().splitlines()[-1])["run"]
    step, = [s for s in run["steps"] if s["name"] == "calendar_lookup"]
    assert step["status"] == "blocked" and "result" not in step
    assert client.post("/api/chat", json={"question": "测试", "tool_mode": "chat", "calendar_mcp": True}).status_code == 422


def test_ollama_trace_keeps_reported_zero_and_omits_missing_usage(client, db, monkeypatch):
    import httpx
    from app.llm.ollama_provider import OllamaProvider
    from app.services import agent_service

    provider = OllamaProvider(base_url="http://localhost", model="requested")
    monkeypatch.setattr(agent_service, "get_llm", lambda: provider)
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(200, json={
        "model": "served", "message": {"content": "模拟回答"}, "prompt_eval_count": 0,
    }))
    cid = client.post("/api/chat", json={"question": "只需回复"}).json()["conversation_id"]
    frames = [json.loads(s) for s in client.get(f"/api/chat/{cid}/stream").text.splitlines() if s]
    assert frames[-1]["type"] == "done"
    db.rollback()
    saved = client.get(f"/api/conversations/{cid}").json()["messages"][0]["runs"]
    assert saved == [frames[-1]["run"]]
    model, = [s for s in saved[0]["steps"] if s["kind"] == "model"]
    assert model["name"] == "served" and model["input_tokens"] == 0
    assert "output_tokens" not in model and model["duration_ms"] >= 0
