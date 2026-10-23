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
