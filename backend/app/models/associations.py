"""多对多关联表。"""

from sqlalchemy import Column, ForeignKey, Table

from app.database import Base

card_tag = Table(
    "card_tag",
    Base.metadata,
    Column("card_id", ForeignKey("card.id"), primary_key=True),
    Column("tag_id", ForeignKey("tag.id"), primary_key=True),
    mysql_engine="InnoDB",
    mysql_charset="utf8mb4",
)
