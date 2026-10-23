"""卡片路由。"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.card import CardCreate, CardOut, CardPage, CardUpdate
from app.services import card_service

router = APIRouter(prefix="/api", tags=["cards"])


@router.post("/cards", response_model=CardOut, status_code=201)
def create_card(payload: CardCreate, db: Session = Depends(get_db)):
    return card_service.create_card(db, payload)


@router.get("/cards", response_model=CardPage)
def list_cards(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    type: str | None = Query(default=None, description="note / mood 类型过滤"),
    tag: str | None = Query(default=None, description="标签名精确过滤"),
    db: Session = Depends(get_db),
):
    items, total = card_service.list_cards(db, page, page_size, type=type, tag=tag)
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
