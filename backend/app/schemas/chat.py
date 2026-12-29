"""RAG 问答相关请求 / 响应模型。"""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


ToolMode = Literal["chat", "read", "write"]


class LocalModelChoice(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    model: str = Field(min_length=1, max_length=255)
    think: bool | None = None


def stored_model_choice(message):
    return next((LocalModelChoice.model_validate(item["local_model"]) for item in message.citations or []
                 if isinstance(item, dict) and "local_model" in item), None)


def stored_tool_mode(message):
    """历史未记录权限时保留空值，执行端采用只读默认值。"""
    return next((item["tool_mode"] for item in message.citations or []
                 if isinstance(item, dict) and item.get("tool_mode") in ("chat", "read", "write")), None)


def calendar_enabled(message):
    return any(isinstance(i, dict) and i.get("calendar_mcp") is True and i.get("tool_mode") in ("read", "write")
               for i in message.citations or [])


class ChatMaterial(BaseModel):
    truncated: bool = False
    id: UUID
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=32000)


# 任务定义同时用于发送前提示和服务端校验。
REVIEW_SKILLS = {
    "material_review": dict(title="材料对照复盘", version=1, minimum=2, primary="主材料", other="对照材料",
                            prompt="核对主材料中的说法，生成复盘草稿。"),
    "contribution_review": dict(title="个人贡献复盘", version=1, minimum=1, primary="工程材料", other="分工记录",
                                prompt="整理工程事实和人员分工，缺少依据的归属保留待确认。"),
}


class ReviewTask(BaseModel):
    skill: Literal["material_review", "contribution_review"]
    version: Literal[1]
    primary_id: UUID


class ReviewEdit(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    claim: str = Field(min_length=1, max_length=1200)
    finding: str = Field(min_length=1, max_length=1200)
    status: Literal["有依据", "有出入", "待确认"]
    included: bool = True
    owner: Literal["本人", "共同", "队友", "待确认"] | None = None
    supplement: str = Field(default="", max_length=1200)


class ReviewRef(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    source: int = Field(ge=1, le=4)
    start: int = Field(ge=1)
    end: int = Field(ge=1)


class ReviewRow(ReviewEdit):
    refs: list[ReviewRef] = Field(min_length=1, max_length=4)


class ReviewDraft(BaseModel):
    original: list[ReviewRow]
    rows: list[ReviewRow]
    revision: int = 1


class ReviewChanges(BaseModel):
    revision: int = Field(ge=1)
    rows: list[ReviewEdit] = Field(min_length=1, max_length=8)


class FolderVisit(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    eligible: int = Field(ge=1)
    excluded: int = Field(ge=0)
    trace: list[Annotated[str, Field(max_length=2500)]] = Field(max_length=52)


class StdioChoice(BaseModel):
    server: str
    version: str
    tool: str
    signature: str


def stored_grants(message):
    return next((i["stdio_grants"] for i in message.citations or [] if isinstance(i, dict) and "stdio_grants" in i), [])


class ChatAskIn(BaseModel):
    """发起提问请求体：question 必填；conversation_id 为空则新建会话。"""

    tool_mode: ToolMode | None = None
    calendar_mcp: bool = False
    stdio_tools: list[StdioChoice] = Field(default_factory=list, max_length=12)
    local_model: LocalModelChoice | None = None
    folder: FolderVisit | None = None
    task: ReviewTask | None = None
    materials: list[ChatMaterial] | None = Field(default=None, min_length=1, max_length=4)
    question: str = Field(min_length=1, max_length=2000, description="用户提问")
    portfolio_id: int | None = Field(default=None, ge=1)
    conversation_id: int | None = Field(default=None, description="复用会话 id，空则新建")


class ChatAskOut(BaseModel):
    """发起提问响应体。"""

    conversation_id: int
    message_id: int
    attempt_id: UUID | None = None


class AttemptContext(BaseModel):
    archive_revision: int
    provider: str
    model: str
    endpoint_id: str


class AttemptSource(BaseModel):
    portfolio_id: int | None
    source_id: UUID
    title: str
    revision: int
    content: str = Field(max_length=2400)


class AttemptEvidenceCheck(BaseModel):
    requested: list[str] = Field(max_length=5)
    added_source_ids: list[UUID] = Field(max_length=4)
    remaining: list[str] = Field(max_length=5)


class AttemptOut(BaseModel):
    id: UUID
    number: int
    context: AttemptContext
    status: Literal["pending", "running", "succeeded", "failed", "interrupted"]
    stage: Literal["queued", "selection", "answer"]
    sources: list[AttemptSource] = Field(default_factory=list, max_length=4)
    events: list[str] = Field(default_factory=list)
    draft: ReviewDraft | None = None
    evidence_check: AttemptEvidenceCheck | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error_code: str | None = None
    detail: str | None = None
    answer_id: int | None = None


class RetryIn(BaseModel):
    previous_attempt_id: UUID | None = None
    confirmed_context: AttemptContext | None = None


class RetryConfirmation(BaseModel):
    previous: AttemptContext
    current: AttemptContext


class RetryOut(BaseModel):
    attempt_id: UUID | None = None
    confirmation: RetryConfirmation | None = None


class MessageOut(BaseModel):
    """单条消息响应体。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    citations: list | None
    folder: FolderVisit | None = None
    task: ReviewTask | None = None
    materials: list[ChatMaterial] = Field(default_factory=list)
    tools: list[dict] = Field(default_factory=list)
    runs: list[dict] = Field(default_factory=list)
    tool_mode: ToolMode | None = None
    calendar_mcp: bool = False
    stdio_grants: list[dict] = Field(default_factory=list)
    local_model: LocalModelChoice | None = None
    attempts: list[AttemptOut] = Field(default_factory=list)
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
