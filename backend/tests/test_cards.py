"""卡片 CRUD、分页、标签绑定 / 去重 / 解绑 测试。"""


def _create(client, type="note", content="内容", mood=None, tag_names=None):
    payload = {"type": type, "content": content}
    if mood is not None:
        payload["mood"] = mood
    if tag_names is not None:
        payload["tag_names"] = tag_names
    return client.post("/api/cards", json=payload)


def test_create_note_card(client):
    resp = _create(client, type="note", content="哈希表查找是 O(1)", tag_names=["算法", "学习"])
    assert resp.status_code == 201
    data = resp.json()
    assert data["type"] == "note"
    assert data["content"] == "哈希表查找是 O(1)"
    assert data["mood"] is None
    assert sorted(data["tag_names"]) == sorted(["算法", "学习"])


def test_markdown_content_round_trip(client):
    markdown = "# 梯度下降\n\n**核心**: 沿损失函数负梯度更新参数。\n\n- 计算梯度\n- 更新权重"
    created = _create(client, type="note", content=markdown, tag_names=["机器学习"]).json()
    assert created["content"] == markdown

    fetched = client.get(f"/api/cards/{created['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["content"] == markdown

    updated = client.put(
        f"/api/cards/{created['id']}",
        json={"content": f"{markdown}\n\n> 记录于实验复盘"},
    )
    assert updated.status_code == 200
    assert updated.json()["content"].endswith("> 记录于实验复盘")


def test_create_mood_card_with_mood(client):
    resp = _create(client, type="mood", content="今天刷完题，状态回升", mood="充实", tag_names=["学习"])
    assert resp.status_code == 201
    data = resp.json()
    assert data["type"] == "mood"
    assert data["mood"] == "充实"


def test_create_card_rejects_empty_content(client):
    resp = _create(client, type="note", content="")
    assert resp.status_code == 422


def test_create_card_rejects_bad_type(client):
    resp = _create(client, type="diary", content="非法类型")
    assert resp.status_code == 422


def test_get_card_and_404(client):
    created = _create(client, type="note", content="某张卡").json()
    resp = client.get(f"/api/cards/{created['id']}")
    assert resp.status_code == 200
    assert resp.json()["content"] == "某张卡"

    assert client.get("/api/cards/999999").status_code == 404


def test_tag_dedup_and_reuse(client):
    # 同一卡片重复标签去重
    resp = _create(client, type="note", content="A", tag_names=["算法", "算法", " 算法 "])
    assert resp.status_code == 201
    assert resp.json()["tag_names"] == ["算法"]

    # 第二张卡复用同一标签，不产生重复 Tag 行
    _create(client, type="mood", content="B", mood="平静", tag_names=["算法", "生活"])
    tags = client.get("/api/tags").json()
    names = sorted(t["name"] for t in tags)
    assert names == sorted(["算法", "生活"])
    assert len(tags) == 2


def test_list_cards_desc_order_and_pagination(client):
    created = [
        _create(client, type="note", content=f"卡片{i}").json()["id"] for i in range(5)
    ]
    resp = client.get("/api/cards", params={"page": 1, "page_size": 2})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 5
    assert len(body["items"]) == 2
    # 时间流按 created_at 倒序，新创建的在前
    assert body["items"][0]["id"] == created[-1]
    assert body["items"][1]["id"] == created[-2]

    resp2 = client.get("/api/cards", params={"page": 3, "page_size": 2})
    assert len(resp2.json()["items"]) == 1


def test_update_card_content_and_tags(client):
    created = _create(client, type="note", content="旧内容", tag_names=["旧标签"]).json()
    resp = client.put(
        f"/api/cards/{created['id']}",
        json={"content": "新内容", "tag_names": ["新标签1", "新标签2"]},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["content"] == "新内容"
    assert data["tag_names"] == ["新标签1", "新标签2"]
    # 旧标签已从该卡片解绑（孤儿标签仍保留在标签库中，供后续复用）
    assert "旧标签" not in data["tag_names"]


def test_update_card_keeps_untouched_fields(client):
    created = _create(client, type="mood", content="原文", mood="焦虑", tag_names=["生活"]).json()
    resp = client.put(f"/api/cards/{created['id']}", json={"content": "改过的文"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["content"] == "改过的文"
    assert data["mood"] == "焦虑"
    assert data["tag_names"] == ["生活"]


def test_update_nonexistent_card(client):
    resp = client.put("/api/cards/999999", json={"content": "x"})
    assert resp.status_code == 404


def test_delete_card(client):
    created = _create(client, type="note", content="待删除").json()
    resp = client.delete(f"/api/cards/{created['id']}")
    assert resp.status_code == 204
    assert client.get(f"/api/cards/{created['id']}").status_code == 404


def test_delete_nonexistent_card(client):
    assert client.delete("/api/cards/999999").status_code == 404
