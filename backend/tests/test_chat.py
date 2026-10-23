"""RAG 问答链路测试：LLM 抽象层（mock）、向量库、SSE 流式、会话列表 / 详情。

约定：LLM_PROVIDER=mock + CHROMA_MODE=ephemeral（不依赖真实 Ollama 与磁盘）。
conftest 已先 import app.main，因此环境切换靠 monkeypatch.setenv，
get_llm()/get_vector_store() 按当前 env 的缓存键取实例，env 变了自然换。
"""

import json
import math

import pytest

import app.main  # noqa: F401
from app.main import app
from app.routers import chat as chat_router

# 路由注册：同 test_search 的做法，主线未在 main.py 挂载时本地补挂（幂等）
if not any(getattr(r, "path", "") == "/api/chat" for r in app.routes):
    app.include_router(chat_router.router)


@pytest.fixture(autouse=True)
def _mock_env(monkeypatch):
    """全部测试统一用 mock provider + 内存向量库。"""
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("CHROMA_MODE", "ephemeral")


# ---------- LLM 抽象层（mock） ----------

def test_mock_embed_dim_64_and_deterministic():
    from app.llm import embed_texts

    v1 = embed_texts(["你好，世界"])
    v2 = embed_texts(["你好，世界"])
    assert len(v1) == 1 and len(v1[0]) == 64
    # 同文本两次结果完全一致（确定性哈希）
    assert v1 == v2
    # 已归一化：L2 范数 = 1
    norm = math.sqrt(sum(x * x for x in v1[0]))
    assert abs(norm - 1.0) < 1e-6
    # 不同文本向量不同
    assert embed_texts(["另一段文本"]) != v1


def test_mock_chat_streams_mock_text():
    from app.llm import get_llm

    chunks = list(get_llm().chat([{"role": "user", "content": "你好"}]))
    assert "".join(chunks).startswith("MOCK")
    assert get_llm().chat_complete([{"role": "user", "content": "你好"}]) == "".join(chunks)


# ---------- RAG 完整链路 ----------

def _create_cards(client):
    """造 3 张卡并手动重建索引（M3 主线接入卡片钩子前，同步靠 rebuild）。"""
    from app.services import rag_service
    from tests.conftest import TestSession

    for i, content in enumerate(
        ["哈希表查找平均时间复杂度是 O(1)", "快排平均 O(n log n)", "今天心情不错，散步很放松"]
    ):
        resp = client.post(
            "/api/cards",
            json={"type": "note", "content": content, "tag_names": ["算法"] if i < 2 else ["生活"]},
        )
        assert resp.status_code == 201

    db = TestSession()
    try:
        indexed = rag_service.rebuild_index(db)
    finally:
        db.close()
    assert indexed == 3


def _collect_stream(client, url):
    """消费 SSE 流，返回解析后的帧列表。"""
    frames = []
    with client.stream("GET", url) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        for line in resp.iter_lines():
            line = line.strip()
            if line:
                frames.append(json.loads(line))
    return frames


def test_ask_then_stream_full_flow(client):
    _create_cards(client)

    resp = client.post("/api/chat", json={"question": "哈希表的复杂度是多少？"})
    assert resp.status_code == 201
    data = resp.json()
    conversation_id, message_id = data["conversation_id"], data["message_id"]
    assert isinstance(conversation_id, int) and isinstance(message_id, int)

    frames = _collect_stream(client, f"/api/chat/{conversation_id}/stream")
    types = [f["type"] for f in frames]

    # 逐字 mock：必有多个 delta 帧且文本含 MOCK
    assert "delta" in types and types[0] == "delta"
    delta_text = "".join(f["text"] for f in frames if f["type"] == "delta")
    assert "MOCK" in delta_text
    # 结束帧：citations 非空（mock 哈希向量下 top-k 仍能命中），顺序在所有 delta 之后
    assert types[-1] == "done"
    done = frames[-1]
    assert isinstance(done["message_id"], int) and done["message_id"] != message_id
    assert len(done["citations"]) > 0
    for c in done["citations"]:
        assert set(c) == {"card_id", "content", "score"}
        assert 0 < c["score"] <= 1


def test_conversation_detail_after_stream(client, db):
    _create_cards(client)
    conversation_id = client.post("/api/chat", json={"question": "排序算法哪家强？"}).json()[
        "conversation_id"
    ]
    _collect_stream(client, f"/api/chat/{conversation_id}/stream")

    # stream_answer 用独立连接提交 assistant 消息；client 覆盖依赖共享同一个 db 会话，
    # 其 REPEATABLE READ 快照冻结在流式请求之前，先 rollback 结束该事务再读
    db.rollback()

    detail = client.get(f"/api/conversations/{conversation_id}")
    assert detail.status_code == 200
    body = detail.json()
    # 一问一答共 2 条消息，assistant 消息带 citations
    assert len(body["messages"]) == 2
    assert body["messages"][0]["role"] == "user"
    assert body["messages"][0]["content"] == "排序算法哪家强？"
    assert body["messages"][1]["role"] == "assistant"
    assert body["messages"][1]["citations"] and len(body["messages"][1]["citations"]) > 0


def test_conversations_list_desc_and_title(client):
    _create_cards(client)
    cid1 = client.post("/api/chat", json={"question": "第一个问题，关于哈希表"}).json()["conversation_id"]
    # 第二问复用同一会话，验证 conversation_id 传参生效
    again = client.post("/api/chat", json={"question": "第二个问题", "conversation_id": cid1})
    assert again.status_code == 201
    assert again.json()["conversation_id"] == cid1

    cid2 = client.post("/api/chat", json={"question": "另一个独立会话的问题"}).json()["conversation_id"]

    resp = client.get("/api/conversations")
    assert resp.status_code == 200
    items = resp.json()
    assert [c["id"] for c in items] == [cid2, cid1]  # 倒序
    # 标题取首条用户消息前 20 字
    assert items[1]["title"] == "第一个问题，关于哈希表"

    # 详情里两条 user 消息都在
    detail = client.get(f"/api/conversations/{cid1}").json()
    assert [m["content"] for m in detail["messages"]] == ["第一个问题，关于哈希表", "第二个问题"]


def test_stream_without_pending_question(client):
    _create_cards(client)
    conversation_id = client.post("/api/chat", json={"question": "问一次就答完"}).json()[
        "conversation_id"
    ]
    _collect_stream(client, f"/api/chat/{conversation_id}/stream")

    # 已回答完毕（末尾是 assistant），再拉流应返回 error 帧
    frames = _collect_stream(client, f"/api/chat/{conversation_id}/stream")
    assert frames == [{"type": "error", "detail": "没有待回答的问题"}]


def test_ask_nonexistent_conversation_404(client):
    resp = client.post("/api/chat", json={"question": "你好", "conversation_id": 999999})
    assert resp.status_code == 404
    assert resp.json()["detail"] == "会话不存在"


def test_stream_nonexistent_conversation_404(client):
    resp = client.get("/api/chat/999999/stream")
    assert resp.status_code == 404
    assert client.get("/api/conversations/999999").status_code == 404


def test_ask_validation(client):
    # 空问题 / 超长问题都应 422
    assert client.post("/api/chat", json={"question": ""}).status_code == 422
    assert client.post("/api/chat", json={"question": "长" * 2001}).status_code == 422


def test_reindex_endpoint(client):
    _create_cards(client)
    resp = client.post("/api/chat/reindex")
    assert resp.status_code == 200
    assert resp.json() == {"indexed": 3}
