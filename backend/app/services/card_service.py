"""卡片业务逻辑：CRUD + 标签多对多绑定 + RAG 索引同步 + 情绪自动标注。"""

import logging

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.constants.categories import normalize_category
from app.models import Card, Tag
from app.models.associations import card_tag
from app.schemas.card import CardCreate, CardUpdate
from app.services.mood_service import auto_tag_mood, normalize_mood

logger = logging.getLogger(__name__)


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


def _sync_vector_upsert(card: Card) -> None:
    """把卡片写进向量索引; 索引服务缺席时静默跳过。"""
    try:
        from app.services import rag_service

        rag_service.index_card(card)
    except Exception as e:  # noqa: BLE001 向量化失败不影响主流程
        logger.debug("向量索引同步跳过: %s", e)


def _sync_vector_remove(card_id: int) -> None:
    try:
        from app.services import rag_service

        rag_service.remove_card(card_id)
    except Exception as e:  # noqa: BLE001
        logger.debug("向量索引删除跳过: %s", e)


def create_card(db: Session, data: CardCreate, *, commit: bool = True) -> Card:
    mood = normalize_mood(data.mood)
    card = Card(
        type=data.type,
        content=data.content,
        mood=mood,
        category=normalize_category(data.category),
    )
    card.tags = _get_or_create_tags(db, data.tag_names)
    db.add(card)
    if commit:
        db.commit()
        db.refresh(card)
        _sync_vector_upsert(card)
    else:
        db.flush()
    return card


def auto_tag_card_async(card_id: int) -> None:
    """后台任务:心情卡情绪缺省时由 LLM 补标注。

    本地模型推理需要 30-110 秒,绝不能阻塞创建请求;失败静默留空。
    """
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        card = db.get(Card, card_id)
        if card is None or card.type != "mood" or card.mood:
            return
        mood = auto_tag_mood(card.content)
        if not mood:
            return
        card.mood = mood
        db.commit()
    except Exception as e:  # noqa: BLE001 后台任务,任何失败不影响主流程
        logger.debug("情绪后台标注失败: %s", e)
    finally:
        db.close()


def get_card(db: Session, card_id: int) -> Card:
    card = db.get(Card, card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="卡片不存在")
    return card


def list_cards(
    db: Session,
    page: int,
    page_size: int,
    type: str | None = None,
    tag: str | None = None,
    category: str | None = None,
) -> tuple[list[Card], int]:
    """时间流分页; 可选按类型/标签/生活分类过滤。"""
    base = select(Card)
    if type in ("note", "mood"):
        base = base.where(Card.type == type)
    if tag:
        base = base.where(Card.tags.any(Tag.name == tag))
    if category:
        key = normalize_category(category)
        base = base.where(Card.category == key)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    cards = db.scalars(
        base.order_by(Card.created_at.desc(), Card.id.desc())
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
        if field == "mood":
            value = normalize_mood(value)
        elif field == "category":
            value = normalize_category(value)
        setattr(card, field, value)

    db.commit()
    db.refresh(card)
    _sync_vector_upsert(card)
    return card


def delete_card(db: Session, card_id: int) -> None:
    card = get_card(db, card_id)
    db.delete(card)
    db.commit()
    _sync_vector_remove(card_id)


def list_tags(db: Session) -> list[dict]:
    """全部标签 + 各自的卡片计数。"""
    rows = db.execute(
        select(Tag.id, Tag.name, func.count(card_tag.c.card_id).label("cnt"))
        .outerjoin(card_tag, card_tag.c.tag_id == Tag.id)
        .group_by(Tag.id, Tag.name)
        .order_by(Tag.name)
    ).all()
    return [{"id": r[0], "name": r[1], "count": r[2]} for r in rows]
