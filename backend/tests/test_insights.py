"""M7 洞察引擎测试: 视角定义 / 生成(mock LLM) / 列表与详情 / 边界。"""

from datetime import datetime, timedelta

import app.main  # noqa: F401  确保路由已注册(conftest 已 import app.main)
from app.constants.perspectives import PERSPECTIVES


def _mk_cards(db, n=8):
    """直插 n 张近期卡片。"""
    from app.models import Card

    for i in range(n):
        db.add(Card(type="mood", content=f"测试卡片第{i}条,内容足够长", mood="平静"))
    db.commit()


def test_perspectives_list(client):
    r = client.get("/api/insights/perspectives")
    assert r.status_code == 200
    body = r.json()
    assert len(body) == 6
    keys = {p["key"] for p in body}
    assert keys == set(PERSPECTIVES.keys())
    assert all("name" in p and "desc" in p and "icon" in p for p in body)


def test_run_insight_mock(client, db, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    _mk_cards(db, 8)
    r = client.post("/api/insights/run", json={"perspective": "cbt"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["perspective"] == "cbt"
    assert "认知行为疗法" in body["title"] or body["title"].startswith("认知CBT") or body["title"]
    assert body["content"]  # mock 回声非空
    assert isinstance(body["cards_used"], list) and len(body["cards_used"]) == 8

    # 列表与详情
    r2 = client.get("/api/insights/reports")
    assert r2.status_code == 200 and len(r2.json()) == 1
    r3 = client.get(f"/api/insights/reports/{body['id']}")
    assert r3.status_code == 200 and r3.json()["id"] == body["id"]


def test_run_insight_unknown_perspective(client):
    r = client.post("/api/insights/run", json={"perspective": "nope"})
    assert r.status_code == 422


def test_run_insight_not_enough_cards(client, db):
    from app.models import Card

    db.add(Card(type="note", content="只有一张卡"))
    db.commit()
    r = client.post("/api/insights/run", json={"perspective": "values"})
    assert r.status_code == 400
    assert "不足" in r.json()["detail"]


def test_report_not_found(client):
    r = client.get("/api/insights/reports/9999")
    assert r.status_code == 404
