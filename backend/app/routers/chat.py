"""RAG 问答路由：发起提问、SSE 流式回答、会话列表 / 详情、重建索引。"""

from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import APIRouter, Depends, HTTPException, Request
from app.routers.stdio import require_local, authorized
from fastapi.responses import StreamingResponse
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.llm import LLMError, local_models
from app.models import Conversation, Message
from app.models.portfolio import Portfolio
from app.schemas.chat import (
    ChatAskIn,
    stored_tool_mode,
    stored_grants,
    calendar_enabled,
    stored_model_choice,
    ChatMaterial,
    REVIEW_SKILLS,
    ReviewTask,
    FolderVisit,
    ReviewChanges,
    ChatAskOut,
    ConversationDetailOut,
    ConversationOut,
    MessageOut,
    RetryIn,
    RetryOut,
)
from app.services import agent_service, portfolio_attempts, rag_service, review_skill
from app.services.run_trace import runs_for

from app.services.directory_selection import DirectoryPage, choose

router = APIRouter(prefix="/api", tags=["chat"])

# 会话标题取首条用户消息的前 N 个字符
TITLE_MAX_LEN = 20


def _conversation_title(conversation: Conversation) -> str:
    """会话标题：首条用户消息内容前 20 字，无消息时给空串。"""
    first_user = next(
        (m for m in conversation.messages if m.role == "user"),
        None,
    )
    return first_user.content[:TITLE_MAX_LEN] if first_user else ""


def _get_conversation(db: Session, conversation_id: int) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    return conversation


@router.post("/chat-directory/choose")
def choose_directory(page: DirectoryPage):
    return choose(page)


@router.get("/chat-skills")
def list_skills():
    return REVIEW_SKILLS


@router.get("/chat/local-models")
def list_local_models():
    try:
        return local_models()
    except LLMError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/chat", response_model=ChatAskOut, response_model_exclude_none=True, status_code=201)
def ask_question(payload: ChatAskIn, request: Request, db: Session = Depends(get_db)):
    """发起提问：落库 user 消息，返回会话与消息 id，前端随后拉取流式回答。"""
    if payload.stdio_tools:
        require_local(request)
    conversation_id, message_id, attempt_id = rag_service.ask(db, payload)
    return ChatAskOut(conversation_id=conversation_id, message_id=message_id, attempt_id=attempt_id)


@router.get("/chat/{conversation_id}/stream")
def stream_answer(conversation_id: int, request: Request, question_id: int | None = None, attempt_id: UUID | None = None,
                  db: Session = Depends(get_db)):
    """SSE 流式回答：M6 Agent 工具循环(带 tool 帧播报),降级为 M3 纯流式。"""
    _get_conversation(db, conversation_id)  # 会话不存在直接 404，不进流
    return StreamingResponse(
        agent_service.stream_agent_answer(conversation_id, question_id=question_id, attempt_id=attempt_id,
                                          local_stdio=bool(authorized(request))),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(db: Session = Depends(get_db)):
    """会话列表，按创建时间倒序（新的在前）。"""
    conversations = list(
        db.scalars(
            select(Conversation).order_by(Conversation.created_at.desc(), Conversation.id.desc())
        ).all()
    )
    return [
        ConversationOut(
            id=c.id, title=_conversation_title(c), portfolio_id=c.portfolio_id, created_at=c.created_at
        )
        for c in conversations
    ]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailOut)
def get_conversation(conversation_id: int, db: Session = Depends(get_db)):
    """会话详情：会话信息 + 全部消息（含 assistant 消息的 citations）。"""
    conversation = _get_conversation(db, conversation_id)
    detail = ConversationDetailOut(
        conversation=ConversationOut(
            id=conversation.id,
            title=_conversation_title(conversation), portfolio_id=conversation.portfolio_id,
            created_at=conversation.created_at,
        ),
        messages=[
            MessageOut.model_validate(m).model_copy(update={
                "tool_mode": stored_tool_mode(m) if m.role == "user" else None,
                "calendar_mcp": m.role == "user" and calendar_enabled(m),
                "stdio_grants": stored_grants(m) if m.role == "user" else [],
                "local_model": stored_model_choice(m) if m.role == "user" else None,
                "runs": runs_for(m) if m.role == "user" else [],
                "task": ReviewTask.model_validate(task) if (task := portfolio_attempts.task_for(m)) else None,
                "folder": next((FolderVisit.model_validate(i["folder"]) for i in m.citations or [] if isinstance(i, dict) and i.get("folder") and "chat_materials_v1" in i), None),
                "materials": [ChatMaterial.model_validate(item) for item in portfolio_attempts.materials_for(m) or []],
                "tools": [item["event"] for item in (m.citations or [])
                          if isinstance(item, dict) and isinstance(item.get("event"), dict)] if m.role == "user" else [],
                "citations": portfolio_attempts.public_citations(m),
                "attempts": portfolio_attempts.attempts_for(m),
            })
            for m in conversation.messages
        ],
    )
    return detail


@router.post("/conversations/{conversation_id}/messages/{message_id}/retry", response_model=RetryOut)
def retry_question(conversation_id: int, message_id: int, payload: RetryIn, db: Session = Depends(get_db)):
    """为最后一条未成功的经历提问排队，必要时先返回版本变更供确认。"""
    return portfolio_attempts.retry(db, conversation_id, message_id, payload)


@router.delete("/conversations/{conversation_id}/materials-session", status_code=204)
def delete_material_session(conversation_id: int, db: Session = Depends(get_db)):
    conversation = db.get(Conversation, conversation_id, with_for_update=True)
    if not conversation or not any(portfolio_attempts.materials_for(m) for m in conversation.messages):
        raise HTTPException(404, "找不到材料会话")
    db.delete(conversation)
    db.commit()


@router.post("/conversations/{conversation_id}/messages/{message_id}/attempts/{attempt_id}/stop")
def stop_attempt(conversation_id: int, message_id: int, attempt_id: UUID, db: Session = Depends(get_db)):
    return portfolio_attempts.stop(db, conversation_id, message_id, attempt_id)


@router.post("/conversations/{conversation_id}/messages/{message_id}/materials/{material_id}/archive/{portfolio_id}")
def archive_material(conversation_id: int, message_id: int, material_id: UUID, portfolio_id: int,
                     db: Session = Depends(get_db)):
    message = db.get(Message, message_id)
    if not message or message.conversation_id != conversation_id:
        raise HTTPException(404, "找不到材料提问")
    source = next((s for s in portfolio_attempts.materials_for(message) or [] if s["id"] == str(material_id)), None)
    doc = db.get(Portfolio, portfolio_id, with_for_update=True)
    if not source or not doc:
        raise HTTPException(404, "找不到材料或目标档案")
    key = str(uuid5(NAMESPACE_URL, f"mindsight:chat/{conversation_id}/{material_id}/" + source["content"]))
    if any(i["entry"]["id"] == key for i in doc.removed_entries or []):
        raise HTTPException(409, "这份材料已移除，可从最近移除恢复")
    if not any(i["id"] == key for i in doc.entries):
        doc.entries = [*doc.entries, dict(id=key, kind="material", location="", title=source["title"], content=source["content"])]
        doc.revision += 1
        db.commit()
    return {"source_id": key}


@router.put("/conversations/{cid}/messages/{mid}/attempts/{aid}/review")
def edit_review(cid: int, mid: int, aid: UUID, changes: ReviewChanges, db: Session = Depends(get_db)):
    return review_skill.revise(db, cid, mid, aid, changes)


@router.get("/conversations/{cid}/messages/{mid}/attempts/{aid}/review/preview")
def preview_review(cid: int, mid: int, aid: UUID, revision: int, db: Session = Depends(get_db)):
    _, _, run = review_skill.load(db, cid, mid, aid, revision)
    return {"content": review_skill.note(run)}


@router.post("/conversations/{cid}/messages/{mid}/attempts/{aid}/review/archive/{pid}")
def archive_review(cid: int, mid: int, aid: UUID, pid: int, revision: int, db: Session = Depends(get_db)):
    return review_skill.archive(db, cid, mid, aid, revision, pid)


@router.post("/chat/reindex")
def reindex(db: Session = Depends(get_db)):
    """全量重建向量索引（初始化 / 回填用，M3 主线接入卡片钩子前的手动入口）。"""
    indexed = rag_service.rebuild_index(db)
    return {"indexed": indexed}


@router.post("/conversations/{conversation_id}/messages/{message_id}/note")
def keep_personal_note(conversation_id: int, message_id: int, db: Session = Depends(get_db)):
    """将本人明确选中的发言原样记入所属经历，重试保留同一条笔记。"""
    conversation = _get_conversation(db, conversation_id)
    message = db.get(Message, message_id)
    if message is None or message.conversation_id != conversation_id:
        raise HTTPException(404, "找不到这条发言")
    if not conversation.portfolio_id or message.role != "user":
        raise HTTPException(422, "只能从经历对话中保存本人发言")
    doc = db.get(Portfolio, conversation.portfolio_id)
    if doc is None:
        raise HTTPException(404, "经历档案不存在")
    source_id = str(uuid5(NAMESPACE_URL, f"mindsight:portfolio/{doc.id}/conversation/{conversation_id}/message/{message_id}"))
    if any(item["entry"]["id"] == source_id for item in doc.removed_entries or []):
        raise HTTPException(409, "这条笔记已移除，请从经历的最近移除恢复")
    if not any(entry["id"] == source_id for entry in doc.entries):
        entry = {"id": source_id, "kind": "note", "title": "本人补充 · " + message.content.strip()[:45],
                 "location": "", "content": message.content}
        result = db.execute(update(Portfolio).where(Portfolio.id == doc.id, Portfolio.revision == doc.revision)
                            .values(entries=[*doc.entries, entry], revision=doc.revision + 1))
        if not result.rowcount:
            raise HTTPException(409, "档案刚刚更新，请再点一次保存")
        db.commit()
    return {"source_id": source_id}
