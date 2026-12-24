"""经历档案及其可独立引用的笔记和材料。"""

from datetime import datetime

from sqlalchemy import JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Portfolio(Base):
    __tablename__ = "portfolio"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    categories: Mapped[list] = mapped_column(JSON)
    entries: Mapped[list] = mapped_column(JSON)
    overview: Mapped[str] = mapped_column(JSON)
    draft: Mapped[str] = mapped_column(JSON)
    candidates: Mapped[list | None] = mapped_column(JSON, nullable=True)
    removed_entries: Mapped[list | None] = mapped_column(JSON, nullable=True)
    revision: Mapped[int] = mapped_column(default=1)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.now, onupdate=datetime.now)

