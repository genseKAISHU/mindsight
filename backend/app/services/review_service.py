"""每日回顾: 今天的卡片 + 时间浪冲回的一张旧卡。

旧卡抽样采用对数时间加权: 越老的卡片被冲回的概率略高
(weight = log(1 + 天数)),但不会完全淹没近期卡片。
"""

import math
import random
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Card


def today_cards(db: Session) -> list[Card]:
    """今天写下的卡片(倒序)。"""
    lo = datetime.combine(date.today(), datetime.min.time())
    hi = datetime.combine(date.today(), datetime.max.time())
    return list(
        db.scalars(
            select(Card)
            .where(Card.created_at >= lo, Card.created_at <= hi)
            .order_by(Card.created_at.desc())
        ).all()
    )


def resurface_card(db: Session, min_age_days: int = 7, pool_size: int = 400) -> Card | None:
    """从旧卡池里按时间加权随机抽一张; 池子空则 None。"""
    cutoff = datetime.now() - timedelta(days=min_age_days)
    pool = list(
        db.scalars(
            select(Card)
            .where(Card.created_at < cutoff)
            .order_by(Card.created_at.desc())
            .limit(pool_size)
        ).all()
    )
    if not pool:
        return None
    now = datetime.now()
    weights = [math.log1p((now - c.created_at).days + 1) for c in pool]
    return random.choices(pool, weights=weights, k=1)[0]
