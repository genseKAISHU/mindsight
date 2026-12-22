"""RAG 问答相关请求 / 响应模型。"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ChatAskIn(BaseModel):
    """发起提问请求体：question 必填；conversation_id 为空则新建会话。"""

    question: str = Field(min_length=1, max_length=2000, description="用户提问")
    portfolio_id: int | None = Field(default=None, ge=1)
    conversation_id: int | None = Field(default=None, description="复用会话 id，空则新建")


class ChatAskOut(BaseModel):
    """发起提问响应体。"""

    conversation_id: int
    message_id: int


class MessageOut(BaseModel):
    """单条消息响应体。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    citations: list | None
    tools: list[dict] = Field(default_factory=list)
    created_at: datetime


class ConversationOut(BaseModel):
    """会话列表项：title 取首条用户消息前 20 字。"""

    id: int
    title: str
    portfolio_id: int | None = None
    created_at: datetime


class ConversationDetailOut(BaseModel):
    """会话详情：会话信息 + 全部消息（按时间正序）。"""

    conversation: ConversationOut
    messages: list[MessageOut]
