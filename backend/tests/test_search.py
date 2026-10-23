"""全文搜索测试：中文检索命中、无命中、标签过滤、空关键词、分页。

说明：/api/search 尚未在 main.py 注册（由主线集成时统一加入），
本模块在导入时自行把路由挂到 app 上，先检查 /api/search 是否已存在，
幂等处理避免重复 include 产生重复路由。
"""

import pytest

from app.main import app
from app.migrations import ensure_fulltext_index
from app.routers import search
from tests.conftest import TEST_ENGINE, _prepare_database  # noqa: F401  显式声明依赖顺序

# 幂等注册搜索路由：app 里已有 /api/search 就不再 include
if not any(getattr(route, "path", "") == "/api/search" for route in app.routes):
    app.include_router(search.router)


@pytest.fixture(scope="session", autouse=True)
def _ensure_fulltext(_prepare_database):
    """会话级：建表之后给测试库的 card.content 补 FULLTEXT ngram 索引。

    conftest 只负责建表（不带全文索引），这里在建表后追加索引；
    ensure_fulltext_index 本身幂等，与其它模块共用会话时也安全。
    """
    ensure_fulltext_index(TEST_ENGINE)
    yield


def _create(client, content, tag_names=None, type="note", mood=None):
    """通过现有 POST /api/cards 接口造数据。"""
    payload = {"type": type, "content": content}
    if tag_names is not None:
        payload["tag_names"] = tag_names
    if mood is not None:
        payload["mood"] = mood
    resp = client.post("/api/cards", json=payload)
    assert resp.status_code == 201
    return resp.json()


def test_search_chinese_keyword_hits(client):
    """① 中文关键词只命中包含该词的卡片。"""
    hit = _create(client, "清晨沿着河边跑步五公里，微风很凉爽，心情舒畅。")
    _create(client, "复习哈希表的冲突解决方法，链地址法比开放寻址好懂。")

    resp = client.get("/api/search", params={"q": "跑步"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    assert len(body["items"]) == 1
    assert body["items"][0]["id"] == hit["id"]
    assert "跑步" in body["items"][0]["content"]


def test_search_no_match_returns_empty(client):
    """② 没有命中时返回空列表，状态码 200。"""
    _create(client, "晚饭后散步半小时帮助消化，顺便听了两节播客节目。")

    resp = client.get("/api/search", params={"q": "量子纠缠"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 0
    assert body["items"] == []


def test_search_tag_filter(client):
    """③ tag 过滤：关键词都命中时，只保留标签名精确匹配的卡。"""
    sport = _create(client, "周末和同事去公园跑步，跑完做了拉伸放松。", tag_names=["运动"])
    _create(client, "把夜跑改成晨跑计划，坚持每天早晨跑步二十分钟。", tag_names=["学习"])

    resp = client.get("/api/search", params={"q": "跑步", "tag": "运动"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    assert [item["id"] for item in body["items"]] == [sport["id"]]
    assert body["items"][0]["tag_names"] == ["运动"]


def test_search_empty_q_returns_empty(client):
    """④ q 为空（或只剩操作符字符）返回 200 + 空列表。"""
    _create(client, "今天整理了书桌，把旧笔记归档到抽屉最下层。")

    resp = client.get("/api/search", params={"q": ""})
    assert resp.status_code == 200
    assert resp.json() == {"items": [], "total": 0}

    # 不带 q 参数（默认空串）同样返回空
    resp_default = client.get("/api/search")
    assert resp_default.status_code == 200
    assert resp_default.json() == {"items": [], "total": 0}

    # 全是 BOOLEAN MODE 操作符的输入清洗后为空，也不应报错
    resp_ops = client.get("/api/search", params={"q": "+-*\"()~@<>"})
    assert resp_ops.status_code == 200
    assert resp_ops.json() == {"items": [], "total": 0}


def test_search_pagination_total(client):
    """⑤ 分页：total 始终为命中总数，items 按 page_size 截断。"""
    for i, content in enumerate(
        [
            "第一天早晨跑步三公里，配速六分半，感觉比较轻松。",
            "第二天早晨跑步四公里，途中补充了水分和电解质。",
            "第三天早晨跑步五公里，顺利完成本周的小目标。",
        ],
        start=1,
    ):
        _create(client, content, tag_names=[f"第{i}天"])

    resp_p1 = client.get("/api/search", params={"q": "跑步", "page": 1, "page_size": 2})
    assert resp_p1.status_code == 200
    body_p1 = resp_p1.json()
    assert body_p1["total"] == 3
    assert len(body_p1["items"]) == 2

    resp_p2 = client.get("/api/search", params={"q": "跑步", "page": 2, "page_size": 2})
    assert resp_p2.status_code == 200
    body_p2 = resp_p2.json()
    assert body_p2["total"] == 3
    assert len(body_p2["items"]) == 1

    # 两页 id 不重叠，合起来正好是全部命中
    ids_p1 = {item["id"] for item in body_p1["items"]}
    ids_p2 = {item["id"] for item in body_p2["items"]}
    assert ids_p1 & ids_p2 == set()
    assert len(ids_p1 | ids_p2) == 3
