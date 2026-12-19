"""卡片相关请求 / 响应模型。"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CardCreate(BaseModel):
    """创建卡片请求体。"""

    type: Literal["note", "mood"]
    content: str = Field(min_length=1, max_length=10000, description="卡片正文")
    mood: str | None = Field(default=None, max_length=32, description="心情卡情绪，仅心情卡使用")
    category: Literal["course", "competition", "project", "other"] | None = Field(
        default=None, description="大学生活归档分类：课程/竞赛/项目/其他"
    )
    tag_names: list[str] = Field(default_factory=list, description="标签名列表，自动去重")

    @field_validator("tag_names")
    @classmethod
    def _clean_tag_names(cls, value: list[str]) -> list[str]:
        return [name.strip() for name in value if name and name.strip()]


class CardUpdate(BaseModel):
    """更新卡片请求体，只更新传入的字段。"""

    type: Literal["note", "mood"] | None = None
    content: str | None = Field(default=None, min_length=1, max_length=10000)
    mood: str | None = Field(default=None, max_length=32)
    category: Literal["course", "competition", "project", "other"] | None = None
    tag_names: list[str] | None = None

    @field_validator("tag_names")
    @classmethod
    def _clean_tag_names(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return [name.strip() for name in value if name and name.strip()]


class CardOut(BaseModel):
    """卡片响应体。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    content: str
    mood: str | None
    category: str | None
    tag_names: list[str]
    created_at: datetime
    updated_at: datetime


class CardPage(BaseModel):
    """分页响应体。"""

    items: list[CardOut]
    total: int
