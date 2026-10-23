"""洞察报告模型: 某视角下对近期卡片的 LLM 分析。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class InsightReport(Base):
    __tablename__ = "insight_report"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    perspective: Mapped[str] = mapped_column(String(32), nullable=False, comment="视角 key,如 cbt/values")
    title: Mapped[str] = mapped_column(String(128), nullable=False, default="", comment="报告标题")
    content: Mapped[str] = mapped_column(Text, nullable=False, comment="Markdown 正文")
    cards_used: Mapped[str] = mapped_column(Text, nullable=True, comment="引用的卡片 id JSON 数组")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
