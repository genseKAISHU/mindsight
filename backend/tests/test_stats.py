"""M4 统计接口测试: 热力图 / 情绪曲线 / 总览 / 标签计数。"""

from datetime import datetime, timedelta

import pytest
from app.main import app

# ---- 路由注册(幂等): stats / review ----
try:
    from app.routers import stats as stats_router

    if not any(getattr(r, "path", "") == "/api/stats/summary" for r in app.routes):
        app.include_router(stats_router.router)
except Exception:  # pragma: no cover
    pass


def _mk(db, *, type="mood", content="测试内容足够长", mood=None, tags=(), created_at=None):
    """直插卡片(可指定时间),绕过 API 以便造历史数据。"""
    from app.models import Card, Tag

    card = Card(type=type, content=content, mood=mood, created_at=created_at or datetime.now())
    if tags:
        from sqlalchemy import select

        card.tags = []
        for name in tags:
            tag = db.scalar(select(Tag).where(Tag.name == name))
            if tag is None:
                tag = Tag(name=name)
                db.add(tag)
            card.tags.append(tag)
    db.add(card)
    db.commit()
    db.refresh(card)
    return card


def test_summary_and_today(client):
    client.post("/api/cards", json={"type": "note", "content": "今天的第一张知识卡片", "tag_names": ["测试"]})
    r = client.get("/api/stats/summary")
    assert r.status_code == 200
    body = r.json()
    assert body["total_cards"] >= 1
    assert body["today_count"] >= 1
    assert body["streak_days"] >= 1
    assert body["total_tags"] >= 1


def test_heatmap_fills_range(client, db):
    _mk(db, mood="开心", content="今天心情很好去跑了步", tags=["跑步"])
    r = client.get("/api/stats/heatmap")
    assert r.status_code == 200
    items = r.json()["items"]
    # 默认 140 天跨度,逐日补零
    assert len(items) == 140
    today_item = items[-1]
    assert today_item["count"] >= 1
    assert today_item["dominant_mood"] == "开心"
    assert today_item["mood_score"] == 2.0


def test_heatmap_custom_range(client, db):
    _mk(db, content="知识卡占位内容", type="note")
    r = client.get(
        "/api/stats/heatmap",
        params={"start": "2026-01-01", "end": "2026-01-07"},
    )
    assert r.status_code == 200
    assert len(r.json()["items"]) == 7


def test_mood_curve(client, db):
    # 造三天数据: 前天开心+2,昨天焦虑-1.5,今天开心+2 与 平静+1 → 均分 1.5
    now = datetime.now()
    _mk(db, mood="开心", content="前天很开心做了好吃的饭", created_at=now - timedelta(days=2))
    _mk(db, mood="焦虑", content="昨天有点焦虑项目进度", created_at=now - timedelta(days=1))
    _mk(db, mood="开心", content="今天开心地写代码", created_at=now)
    _mk(db, mood="平静", content="今天傍晚很平静地散步", created_at=now)
    r = client.get("/api/stats/mood", params={"days": 7})
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 7
    today = items[-1]
    assert today["mood_score"] == 1.5
    assert today["dominant_mood"] in ("开心", "平静")
    assert items[-2]["mood_score"] == -1.5


def test_heatmap_bad_date(client):
    r = client.get("/api/stats/heatmap", params={"start": "not-a-date"})
    assert r.status_code == 422
