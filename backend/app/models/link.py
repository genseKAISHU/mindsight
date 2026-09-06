"""Link 双链模型（v0 只建表，功能 M4+）。"""

from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Link(Base):
    __tablename__ = "link"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    from_card_id: Mapped[int] = mapped_column(ForeignKey("card.id"), nullable=False)
    to_card_id: Mapped[int] = mapped_column(ForeignKey("card.id"), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True, comment="双链备注")
