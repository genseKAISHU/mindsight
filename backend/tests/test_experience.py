"""大学生活归档与经验凝结的接口测试。

覆盖：卡片带生活分类创建 / 按分类过滤 / 归档统计 / 经验凝结（mock 模型下的结构化返回）。
"""


def _mk(client, content, category=None, tags=None, type_="note"):
    payload = {"type": type_, "content": content, "tag_names": tags or []}
    if category:
        payload["category"] = category
    resp = client.post("/api/cards", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_card_category_round_trip_and_filter(client):
    a = _mk(client, "高数期中复习：极限与连续", category="course", tags=["高数"])
    assert a["category"] == "course"
    b = _mk(client, "服务外包大赛答辩稿", category="competition")
    c = _mk(client, "MindSight 卡片接口联调", category="project")

    listed = client.get("/api/cards", params={"category": "course"}).json()
    assert listed["total"] == 1
    assert listed["items"][0]["id"] == a["id"]

    all_cards = client.get("/api/cards").json()
    assert all_cards["total"] == 3

    updated = client.put(f"/api/cards/{b['id']}", json={"category": "project"}).json()
    assert updated["category"] == "project"
    assert client.get("/api/cards", params={"category": "project"}).json()["total"] == 2
    assert c["category"] == "project"


def test_archive_stats_counts_by_category(client):
    _mk(client, "操作系统进程调度笔记", category="course")
    _mk(client, "蓝桥杯备赛记录", category="competition")
    _mk(client, "毕设 RAG 链路调试", category="project")
    _mk(client, "随手记")

    data = client.get("/api/experience/archive").json()
    by_key = {item["category"]: item["count"] for item in data["items"]}
    assert by_key["course"] == 1
    assert by_key["competition"] == 1
    assert by_key["project"] == 1
    assert by_key["other"] == 0
    assert by_key["unclassified"] == 1
    assert data["total"] == 4


def test_condense_returns_structured_summary(client):
    _mk(client, "课程项目第一次联调失败，原因是本地模型没起来，改成 mock 才通", category="project", tags=["联调"])
    _mk(client, "第二次联调前先检查 .env 与模型服务，一次通过", category="project", tags=["联调"])

    data = client.post("/api/experience/condense", json={"category": "project", "days": 30}).json()
    assert data["category"] == "project"
    assert data["label"] == "项目实践"
    assert data["card_count"] == 2
    assert data["card_ids"]
    assert isinstance(data["summary"], str) and data["summary"]


def test_condense_empty_scope_is_friendly(client):
    data = client.post("/api/experience/condense", json={"category": "competition", "days": 7}).json()
    assert data["card_count"] == 0
    assert data["card_ids"] == []
    assert "没有可凝结" in data["summary"]
