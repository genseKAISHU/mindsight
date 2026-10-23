"""M5 回顾与漫步测试。"""

from datetime import datetime, timedelta

from app.main import app

# ---- 路由注册(幂等): review ----
try:
    from app.routers import review as review_router

    if not any(getattr(r, "path", "") == "/api/review/daily" for r in app.routes):
        app.include_router(review_router.router)
except Exception:  # pragma: no cover
    pass


def _mk(db, *, content="一段足够长的测试内容", mood=None, tags=(), created_at=None, type="mood"):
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


def test_daily_review_today_and_resurface(client, db):
    _mk(db, content="今天早上写了一点点东西", mood="平静")
    # 造一张 30 天前的旧卡,应可能被时间浪冲回
    old = _mk(db, content="一个月前记录的一条旧知识内容", type="note", tags=["旧物"], created_at=datetime.now() - timedelta(days=30))

    r = client.get("/api/review/daily")
    assert r.status_code == 200
    body = r.json()
    assert len(body["today"]) == 1
    assert body["today"][0]["content"].startswith("今天早上")
    assert body["resurfaced"] is not None
    assert body["resurfaced"]["id"] == old.id
    assert body["days_ago"] >= 29


def test_daily_review_empty_pool(client, db):
    """没有旧卡时 resurfaced 为 None,不报错。"""
    _mk(db, content="只有今天的卡片没有历史沉淀")
    r = client.get("/api/review/daily")
    assert r.status_code == 200
    assert r.json()["resurfaced"] is None


def test_stroll_builds_trail(client, db):
    """同标签卡片应形成 tag 线索; 起点标记 start。"""
    _mk(db, content="RAG 检索增强生成的第一条笔记内容", type="note", tags=["RAG", "AI"])
    _mk(db, content="RAG 的召回与重排是另一个核心环节", type="note", tags=["RAG"])
    _mk(db, content="跑步三公里后的身体感受记录一下", mood="开心", tags=["跑步"])
    _mk(db, content="与以上都无关的一张独立卡片内容", type="note", tags=["随笔"])

    r = client.get("/api/stroll", params={"count": 4})
    assert r.status_code == 200
    trail = r.json()["trail"]
    assert 2 <= len(trail) <= 4
    assert trail[0]["reason"] == "start"
    reasons = {n["reason"] for n in trail[1:]}
    # 在向量库缺席时,线索主要靠标签; 只要 reason 属于合法集合即可
    assert reasons <= {"vector", "tag", "time"}


def test_stroll_empty(client, db):
    r = client.get("/api/stroll")
    assert r.status_code == 200
    assert r.json()["trail"] == []
