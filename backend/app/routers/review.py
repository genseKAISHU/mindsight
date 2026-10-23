"""回顾路由: 每日回顾 + 随机漫步。"""

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.card import CardOut
from app.services import review_service, stroll_service

router = APIRouter(prefix="/api", tags=["review"])


class ResurfaceOut(BaseModel):
    """时间浪冲回的旧卡。"""

    card: CardOut
    days_ago: int


class DailyReviewOut(BaseModel):
    """每日回顾响应。"""

    today: list[CardOut]
    resurfaced: CardOut | None
    days_ago: int | None


class StrollNodeOut(BaseModel):
    """线索流中的一个节点。"""

    card: CardOut
    reason: str  # start | vector | tag | time
    via_tag: str | None
    score: float


class StrollOut(BaseModel):
    trail: list[StrollNodeOut]


@router.get("/review/daily", response_model=DailyReviewOut)
def daily_review(db: Session = Depends(get_db)):
    today = review_service.today_cards(db)
    old = review_service.resurface_card(db)
    days_ago = None
    if old is not None:
        days_ago = max(0, (datetime.now() - old.created_at).days)
    return {"today": today, "resurfaced": old, "days_ago": days_ago}


@router.get("/stroll", response_model=StrollOut)
def stroll(count: int = Query(default=9, ge=3, le=15), db: Session = Depends(get_db)):
    nodes = stroll_service.trail(db, count)
    return {"trail": nodes}
