"""RAG 问答业务：索引卡片 → 向量检索 → 组装 prompt → 流式生成 → SSE 下发。"""

from __future__ import annotations

import json
from collections.abc import Iterator

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.database import SessionLocal
from app.llm import get_llm, local_models, read_chat_config
from app.schemas.chat import LocalModelChoice
from app.services import stdio_registry
from app.llm.base import LLMError
from app.models import Card, Conversation, Message
from app.schemas.chat import ChatAskIn
from app.services.portfolio_attempts import queue_first
from app.services.vector_store import ChromaStore, VectorStoreError, get_vector_store

# chroma 默认 L2 距离：> 1.5 视为与问题不相关，直接丢弃
DISTANCE_MAX = 1.5
# 组装 prompt 时最多携带的近期多轮消息条数
HISTORY_LIMIT = 6

SYSTEM_PROMPT_WITH_HITS = (
    "你是『心知』的私人笔记助手，只依据下面编号的笔记片段回答，"
    "片段不足以回答就坦诚说明。回答末尾用 [1][2] 标注引用。"
)
SYSTEM_PROMPT_NO_HITS = (
    "你是『心知』的私人笔记助手。当前没有检索到与问题相关的笔记片段，"
    "请坦诚告诉用户暂无相关笔记可参考，并建议用户先把想法记录成卡片再来提问。"
)


# ---------- 索引维护 ----------

def _card_text(card: Card) -> str:
    """卡片入向量库的文本模板：正文 + 标签名。"""
    return f"{card.content}\n标签:{','.join(tag.name for tag in card.tags)}"


def index_card(card: Card) -> None:
    """把单张卡片写入向量库（id 用 str(card.id)，重复写入即覆盖）。"""
    get_vector_store().upsert(
        ids=[str(card.id)],
        texts=[_card_text(card)],
        metadatas=[{"card_id": card.id}],
    )


def remove_card(card_id: int) -> None:
    """卡片删除后同步清理向量。"""
    get_vector_store().delete([str(card_id)])


def rebuild_index(db: Session) -> int:
    """全量重建索引：删除整个 collection 再逐张写入，返回写入的卡片数。

    注意: 本机 MySQL(小皮)约 60s 掐空闲连接——先取出全部文本并立刻 commit
    归还连接,再进入向量化长循环,全程不再触碰 DB。
    """
    store = get_vector_store()
    if isinstance(store, ChromaStore):
        store._drop_and_recreate()  # noqa: SLF001  重建是向量库自身职责
    cards = list(db.scalars(select(Card)).all())
    texts = [(str(card.id), _card_text(card)) for card in cards]  # selectin 标签在此全部载入
    db.commit()  # 结束事务归还连接,避免 embedding 循环期间连接被掐
    for card_id, text in texts:
        store.upsert(ids=[card_id], texts=[text], metadatas=[{"card_id": int(card_id)}])
    return len(texts)


# ---------- 检索与 prompt ----------

def retrieve(question: str, k: int | None = None) -> list[dict]:
    """向量检索：question 向量化后取 top-k，过滤距离过远的命中。

    返回 [{card_id, content, score}]，score = 1/(1+distance)，越大越相关。
    """
    top_k = k or config.RAG_TOP_K
    hits = get_vector_store().query([question], top_k)[0]
    results = []
    for hit in hits:
        if hit["distance"] > DISTANCE_MAX:
            continue
        results.append(
            {
                "card_id": int(hit["metadata"]["card_id"]),
                "content": hit["document"],
                "score": round(1.0 / (1.0 + hit["distance"]), 6),
            }
        )
    return results


def build_prompt(
    question: str,
    hits: list[dict],
    history: list[dict] | None = None,
) -> list[dict]:
    """组装发送给 LLM 的 messages：系统提示词（含编号片段）+ 近期多轮 + 当前问题。"""
    if hits:
        fragments = "\n".join(
            f"[{i}] {hit['content']}" for i, hit in enumerate(hits, start=1)
        )
        system = f"{SYSTEM_PROMPT_WITH_HITS}\n\n笔记片段：\n{fragments}"
    else:
        system = SYSTEM_PROMPT_NO_HITS

    messages: list[dict] = [{"role": "system", "content": system}]
    # 携带最近多轮历史（最多 HISTORY_LIMIT 条），保持对话连贯
    for msg in (history or [])[-HISTORY_LIMIT:]:
        messages.append({"role": msg["role"], "content": msg["content"]})
    messages.append({"role": "user", "content": question})
    return messages


# ---------- 会话与问答 ----------

def ask(db: Session, payload: ChatAskIn):
    """落库一条用户提问：会话不存在则建，返回 (conversation_id, message_id)。"""
    if payload.conversation_id is None:
        from app.models.portfolio import Portfolio
        if payload.portfolio_id and db.get(Portfolio, payload.portfolio_id) is None:
            raise HTTPException(404, "经历档案不存在")
        conversation = Conversation(portfolio_id=payload.portfolio_id)
        db.add(conversation)
        db.flush()  # 先拿到会话 id
    else:
        conversation = db.get(Conversation, payload.conversation_id, with_for_update=True)
        if conversation is None:
            raise HTTPException(status_code=404, detail="会话不存在")

    if payload.portfolio_id and conversation.portfolio_id != payload.portfolio_id:
        raise HTTPException(409, "请为另一份档案新建对话")
    if payload.tool_mode is not None and (payload.materials or conversation.portfolio_id is not None):
        raise HTTPException(422, "普通对话工具权限仅用于未选档案或材料的提问")

    message = Message(
        conversation_id=conversation.id, role="user", content=payload.question
    )
    from app.schemas.chat import REVIEW_SKILLS
    if payload.folder and (not payload.materials or payload.task or len(payload.materials) > min(3, payload.folder.eligible)):
        raise HTTPException(422, "目录问答需要本次读取的一至三份摘录")
    if payload.task and (len(payload.materials or []) < REVIEW_SKILLS[payload.task.skill]["minimum"] or
                         payload.task.primary_id not in {m.id for m in payload.materials or []}):
        raise HTTPException(422, "所选材料不满足任务要求，请检查数量和材料角色")
    if payload.materials is not None:
        if len({item.id for item in payload.materials}) != len(payload.materials):
            raise HTTPException(422, "本轮材料标识重复")
        message.citations = [{"chat_materials_v1": [item.model_dump(mode="json") for item in payload.materials]}]
        if payload.folder:
            message.citations[0]["folder"] = payload.folder.model_dump()
        if payload.task:
            message.citations[0]["task"] = payload.task.model_dump(mode="json")
    elif any(any(isinstance(i, dict) and "chat_materials_v1" in i for i in m.citations or [])
             for m in conversation.messages if m.role == "user"):
        raise HTTPException(422, "请勾选本轮材料，或新建普通对话")
    if payload.calendar_mcp and (payload.materials or conversation.portfolio_id or payload.tool_mode == "chat"):
        raise HTTPException(422, "日历 MCP 需要普通对话的工具权限")
    if not payload.materials and conversation.portfolio_id is None:
        message.citations = [{"tool_mode": payload.tool_mode or "read", "calendar_mcp": payload.calendar_mcp}]
    choice = payload.local_model
    if payload.stdio_tools:
        if payload.materials or conversation.portfolio_id or payload.tool_mode == "chat":
            raise HTTPException(422, "自定义 MCP 需要普通对话工具权限")
        if choice is None:
            cfg = read_chat_config()
            if cfg.provider != "ollama":
                raise HTTPException(422, "请为本轮选择本机模型")
            choice = LocalModelChoice(model=cfg.model if ":" in cfg.model else cfg.model + ":latest")
        try:
            grants = stdio_registry.grants_for(payload.stdio_tools)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        message.citations = [*(message.citations or []), {"stdio_grants": grants}]
    if choice:
        needs_tools = not payload.materials and (conversation.portfolio_id is not None or payload.tool_mode != "chat")
        try:
            local_models(choice.model, think=choice.think, needs_tools=needs_tools)
        except LLMError as exc:
            raise HTTPException(422, str(exc)) from exc
        message.citations = [*(message.citations or []), {"local_model": choice.model_dump()}]
    attempt_id = queue_first(db, conversation, message) if conversation.portfolio_id is not None or payload.materials else None
    db.add(message)
    db.commit()
    db.refresh(message)
    return conversation.id, message.id, attempt_id


def _sse_frame(obj: dict) -> str:
    """SSE 帧：一行 JSON + 空行。"""
    return json.dumps(obj, ensure_ascii=False) + "\n\n"


def _save_assistant_message(conversation_id: int, content: str, citations: list | None,
                            *, question_id: int | None = None) -> int | None:
    """用独立短会话落库 assistant 消息，返回消息 id。"""
    db = SessionLocal()
    try:
        if question_id is not None:
            db.get(Conversation, conversation_id, with_for_update=True)
            latest = db.scalar(select(Message.id).where(Message.conversation_id == conversation_id)
                               .order_by(Message.id.desc()).limit(1))
            if latest != question_id:
                return None
        message = Message(
            conversation_id=conversation_id,
            role="assistant",
            content=content,
            citations=citations,
        )
        db.add(message)
        db.commit()
        db.refresh(message)
        return message.id
    finally:
        db.close()


def stream_answer(conversation_id: int) -> Iterator[str]:
    """流式回答生成器：检索 → 组装 prompt → LLM 流式生成 → SSE 帧下发。

    帧格式（text/event-stream，每帧一行 JSON）：
    - {"type": "delta", "text": "..."}       逐段生成文本
    - {"type": "done", "citations": [...], "message_id": n}   结束帧，携带引用
    - {"type": "error", "detail": "中文提示"} 异常帧

    连接管理：生成可能持续数十秒，期间不持有数据库连接——读取与落库
    各用独立短会话（SessionLocal 带 pool_pre_ping，checkout 时自动剔除死连接），
    避免 LLM 长流把连接池占满 / 连接被 MySQL 空闲超时掐掉后提交失败。
    LLM/向量库异常时选择「保存一条 assistant 错误说明消息」（二选一中的前者），
    这样会话末尾仍是 assistant 消息，前端重放时状态一致，不会再次触发回答。
    """
    # 阶段 1：读取待答问题与多轮历史（短会话，读完即关）
    db = SessionLocal()
    try:
        conversation = db.get(Conversation, conversation_id)
        if conversation is not None:
            messages = list(
                db.scalars(
                    select(Message)
                    .where(Message.conversation_id == conversation_id)
                    .order_by(Message.id)
                ).all()
            )
        else:
            messages = []
    finally:
        db.close()

    if conversation is None:
        yield _sse_frame({"type": "error", "detail": "会话不存在"})
        return
    if not messages or messages[-1].role != "user":
        yield _sse_frame({"type": "error", "detail": "没有待回答的问题"})
        return

    question = messages[-1].content
    history = [{"role": m.role, "content": m.content} for m in messages[:-1]]

    # 阶段 2：检索 + 组装 prompt（不占数据库连接）
    try:
        hits = retrieve(question)
        prompt = build_prompt(question, hits, history)
    except (LLMError, VectorStoreError) as exc:
        yield _sse_frame({"type": "error", "detail": f"模型服务不可用:{exc}"})
        _save_assistant_message(conversation_id, f"（模型服务不可用:{exc}）", None)
        return

    # 阶段 3：LLM 流式生成，逐段下发 delta 帧
    answer_parts: list[str] = []
    try:
        for piece in get_llm().chat(prompt):
            answer_parts.append(piece)
            yield _sse_frame({"type": "delta", "text": piece})
    except LLMError as exc:
        yield _sse_frame({"type": "error", "detail": f"模型服务不可用:{exc}"})
        _save_assistant_message(conversation_id, f"（模型服务不可用:{exc}）", None)
        return

    # 阶段 4：落库 assistant 消息（新短会话）并下发结束帧
    message_id = _save_assistant_message(conversation_id, "".join(answer_parts), hits)
    yield _sse_frame({"type": "done", "citations": hits, "message_id": message_id})
