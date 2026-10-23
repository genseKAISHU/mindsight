"""统计服务: 热力图 / 情绪曲线 / 总览。"""

from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.constants.moods import mood_score
from app.models import Card, Tag


def _day_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    return datetime.combine(start, datetime.min.time()), datetime.combine(end, datetime.max.time())


def _daily_rows(db: Session, start: date, end: date) -> list:
    """按天聚合: 张数、各情绪出现次数。"""
    lo, hi = _day_bounds(start, end)
    rows = db.execute(
        select(
            func.date(Card.created_at).label("d"),
            func.count(Card.id).label("cnt"),
            Card.mood,
            func.count(Card.id).label("mood_cnt"),
        )
        .where(Card.created_at >= lo, Card.created_at <= hi)
        .group_by("d", Card.mood)
    ).all()
    return rows


def _build_items(db: Session, start: date, end: date) -> list[dict]:
    """把按天×情绪的行折叠成逐日条目。"""
    rows = _daily_rows(db, start, end)
    days: dict[str, dict] = {}
    for d, cnt, mood, _ in rows:
        key = str(d)
        item = days.setdefault(key, {"date": key, "count": 0, "mood_sum": 0.0, "mood_n": 0, "mood_freq": {}})
        item["count"] += cnt
        score = mood_score(mood)
        if score is not None:
            item["mood_sum"] += score * cnt
            item["mood_n"] += cnt
        if mood:
            item["mood_freq"][mood] = item["mood_freq"].get(mood, 0) + cnt

    items = []
    cur = start
    while cur <= end:
        key = cur.isoformat()
        item = days.get(key)
        if item is None:
            items.append({"date": key, "count": 0, "mood_score": None, "dominant_mood": None})
        else:
            avg = round(item["mood_sum"] / item["mood_n"], 2) if item["mood_n"] else None
            dominant = max(item["mood_freq"].items(), key=lambda kv: kv[1])[0] if item["mood_freq"] else None
            items.append({"date": key, "count": item["count"], "mood_score": avg, "dominant_mood": dominant})
        cur += timedelta(days=1)
    return items


def heatmap(db: Session, start: date, end: date) -> list[dict]:
    """日历热力图数据(补零,方便前端直接铺满日历)。"""
    return _build_items(db, start, end)


def mood_curve(db: Session, days: int) -> list[dict]:
    """近 N 天情绪曲线: 每日情绪均分与主导情绪。"""
    end = date.today()
    start = end - timedelta(days=days - 1)
    return _build_items(db, start, end)


def summary(db: Session) -> dict:
    """总览: 卡片数 / 标签数 / 连续记录天数 / 今日张数。"""
    total_cards = db.scalar(select(func.count(Card.id))) or 0
    total_tags = db.scalar(select(func.count(Tag.id))) or 0

    date_rows = db.execute(
        select(func.date(Card.created_at).label("d"), func.count(Card.id).label("c"))
        .group_by("d")
        .order_by(func.date(Card.created_at).desc())
        .limit(400)
    ).all()
    dates_with_cards = {str(r[0]) for r in date_rows}
    today = date.today().isoformat()

    # 连续天数: 今天有卡从今天数; 今天还没有则从昨天数(今天还没过完,不断签)
    anchor = date.today()
    if today not in dates_with_cards:
        anchor = date.today() - timedelta(days=1)
    streak = 0
    cur = anchor
    while cur.isoformat() in dates_with_cards:
        streak += 1
        cur -= timedelta(days=1)

    today_count = sum(r[1] for r in date_rows if str(r[0]) == today)
    return {
        "total_cards": total_cards,
        "total_tags": total_tags,
        "streak_days": streak,
        "today_count": today_count,
    }
