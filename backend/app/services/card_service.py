"""卡片业务逻辑：CRUD + 标签多对多绑定。"""

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Card, Tag
from app.schemas.card import CardCreate, CardUpdate


def _get_or_create_tags(db: Session, tag_names: list[str]) -> list[Tag]:
    """按名字去重地取或建标签，保持输入顺序。"""
    tags: list[Tag] = []
    seen: set[str] = set()
    for name in tag_names:
        name = name.strip()
        if not name or name in seen:
            continue
        seen.add(name)
        tag = db.scalar(select(Tag).where(Tag.name == name))
        if tag is None:
            tag = Tag(name=name)
            db.add(tag)
        tags.append(tag)
    return tags


def create_card(db: Session, data: CardCreate) -> Card:
    card = Card(type=data.type, content=data.content, mood=data.mood)
    card.tags = _get_or_create_tags(db, data.tag_names)
    db.add(card)
    db.commit()
    db.refresh(card)
    return card


def get_card(db: Session, card_id: int) -> Card:
    card = db.get(Card, card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="卡片不存在")
    return card


def list_cards(db: Session, page: int, page_size: int) -> tuple[list[Card], int]:
    total = db.scalar(select(func.count(Card.id))) or 0
    cards = db.scalars(
        select(Card)
        .order_by(Card.created_at.desc(), Card.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return list(cards), total


def update_card(db: Session, card_id: int, data: CardUpdate) -> Card:
    card = get_card(db, card_id)
    payload = data.model_dump(exclude_unset=True)

    if "tag_names" in payload:
        card.tags = _get_or_create_tags(db, payload.pop("tag_names"))

    for field, value in payload.items():
        setattr(card, field, value)

    db.commit()
    db.refresh(card)
    return card


def delete_card(db: Session, card_id: int) -> None:
    card = get_card(db, card_id)
    db.delete(card)
    db.commit()


def list_tags(db: Session) -> list[Tag]:
    return list(db.scalars(select(Tag).order_by(Tag.name)).all())
