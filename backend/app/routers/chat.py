"""RAG 问答路由：发起提问、SSE 流式回答、会话列表 / 详情、重建索引。"""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Conversation, Message
from app.schemas.chat import (
    ChatAskIn,
    ChatAskOut,
    ConversationDetailOut,
    ConversationOut,
    MessageOut,
)
from app.services import agent_service, rag_service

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


@router.post("/chat", response_model=ChatAskOut, status_code=201)
def ask_question(payload: ChatAskIn, db: Session = Depends(get_db)):
    """发起提问：落库 user 消息，返回会话与消息 id，前端随后拉取流式回答。"""
    conversation_id, message_id = rag_service.ask(db, payload)
    return ChatAskOut(conversation_id=conversation_id, message_id=message_id)


@router.get("/chat/{conversation_id}/stream")
def stream_answer(conversation_id: int, db: Session = Depends(get_db)):
    """SSE 流式回答：M6 Agent 工具循环(带 tool 帧播报),降级为 M3 纯流式。"""
    _get_conversation(db, conversation_id)  # 会话不存在直接 404，不进流
    return StreamingResponse(
        agent_service.stream_agent_answer(conversation_id),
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
            MessageOut.model_validate(m) for m in conversation.messages
        ],
    )
    return detail


@router.post("/chat/reindex")
def reindex(db: Session = Depends(get_db)):
    """全量重建向量索引（初始化 / 回填用，M3 主线接入卡片钩子前的手动入口）。"""
    indexed = rag_service.rebuild_index(db)
    return {"indexed": indexed}
