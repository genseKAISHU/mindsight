"""Card 卡片模型：心情卡 / 知识卡共用一张表。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.associations import card_tag


class Card(Base):
    __tablename__ = "card"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    type: Mapped[str] = mapped_column(
        String(16), nullable=False, comment="卡片类型：note 知识卡 / mood 心情卡"
    )
    content: Mapped[str] = mapped_column(Text, nullable=False, comment="卡片正文")
    mood: Mapped[str | None] = mapped_column(
        String(32), nullable=True, comment="心情卡情绪标签，v0 手工输入"
    )
    category: Mapped[str | None] = mapped_column(
        String(16),
        nullable=True,
        comment="大学生活归档分类：course 课程 / competition 竞赛 / project 项目 / other 其他",
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now, nullable=False
    )

    tags: Mapped[list[Tag]] = relationship(  # noqa: F821
        secondary=card_tag, back_populates="cards", lazy="selectin"
    )

    @property
    def tag_names(self) -> list[str]:
        """标签名列表（供 API 序列化），按名称排序保证输出稳定。"""
        return sorted(tag.name for tag in self.tags)
