"""卡片路由。"""

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.orm import Session

from app import config
from app.database import get_db
from app.schemas.card import CardCreate, CardOut, CardPage, CardUpdate
from app.services import card_service

router = APIRouter(prefix="/api", tags=["cards"])


@router.post("/cards", response_model=CardOut, status_code=201)
def create_card(payload: CardCreate, background: BackgroundTasks, db: Session = Depends(get_db)):
    card = card_service.create_card(db, payload)
    # 心情打卡已降级为附带功能：默认不触发情绪自动标注（.env 里 AUTO_TAG_MOOD=true 才开）
    if card.type == "mood" and not card.mood and config.auto_tag_mood_enabled():
        background.add_task(card_service.auto_tag_card_async, card.id)
    return card


@router.get("/cards", response_model=CardPage)
def list_cards(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    type: str | None = Query(default=None, description="note / mood 类型过滤"),
    tag: str | None = Query(default=None, description="标签名精确过滤"),
    category: str | None = Query(
        default=None, description="生活归档分类过滤：course / competition / project / other"
    ),
    db: Session = Depends(get_db),
):
    items, total = card_service.list_cards(
        db, page, page_size, type=type, tag=tag, category=category
    )
    return {"items": items, "total": total}


@router.get("/cards/{card_id}", response_model=CardOut)
def get_card(card_id: int, db: Session = Depends(get_db)):
    return card_service.get_card(db, card_id)


@router.put("/cards/{card_id}", response_model=CardOut)
def update_card(card_id: int, payload: CardUpdate, db: Session = Depends(get_db)):
    return card_service.update_card(db, card_id, payload)


@router.delete("/cards/{card_id}", status_code=204)
def delete_card(card_id: int, db: Session = Depends(get_db)) -> None:
    card_service.delete_card(db, card_id)
