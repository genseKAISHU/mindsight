"""Tag 标签模型。"""

from __future__ import annotations

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.associations import card_tag


class Tag(Base):
    __tablename__ = "tag"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, comment="标签名，唯一")

    cards: Mapped[list[Card]] = relationship(  # noqa: F821
        secondary=card_tag, back_populates="tags"
    )
