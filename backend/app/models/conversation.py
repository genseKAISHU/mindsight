"""Conversation / Message 模型：M3 RAG 问答的会话与消息。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Conversation(Base):
    """一次问答会话，包含若干条 user / assistant 消息。"""

    __tablename__ = "conversation"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, nullable=False
    )
    portfolio_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    summary: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="会话滚动摘要(M6 记忆):消息变多后由 LLM 压缩,注入后续 prompt",
    )

    messages: Mapped[list[Message]] = relationship(
        back_populates="conversation",
        order_by="Message.id",  # 消息按插入顺序（即对话顺序）排列
        cascade="all, delete-orphan",
    )


class Message(Base):
    """会话内单条消息；assistant 消息可携带 citations JSON（引用的卡片列表）。"""

    __tablename__ = "message"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversation.id"), nullable=False, comment="所属会话"
    )
    role: Mapped[str] = mapped_column(
        String(16), nullable=False, comment="角色：user / assistant"
    )
    content: Mapped[str] = mapped_column(Text, nullable=False, comment="消息正文")
    citations: Mapped[list | None] = mapped_column(
        JSON,
        nullable=True,
        comment="assistant 消息引用的卡片 [{card_id, content, score}]",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, nullable=False
    )

    conversation: Mapped[Conversation] = relationship(back_populates="messages")
