import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.database import engine
from app.main import app
from app.services.database_backup import restore, snapshot, validate_rows, write_backup


@pytest.fixture
def restore_target():
    # 始终使用此用例创建的隔离库，绝不清空已存在的库。
    name = f"mindsight_restore_test_{uuid4().hex}"
    with engine.begin() as conn:
        conn.execute(text(f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4"))
    target = create_engine(engine.url.set(database=name))
    try:
        yield target
    finally:
        target.dispose()
        with engine.begin() as conn:
            conn.execute(text(f"DROP DATABASE `{name}`"))


def test_database_backup_roundtrip_and_rollback(client, tmp_path, restore_target):
    portfolio = client.post("/api/portfolios", json={
        "title": "真实归档结构 📝",
        "entries": [{"id": str(uuid4()), "kind": "note", "title": "分工", "content": "调试传感器"}],
    }).json()
    card = client.post("/api/cards", json={"type": "note", "content": "实验记录", "tag_names": ["传感器"]})
    assert card.status_code == 201
    turn = client.post("/api/chat", json={"portfolio_id": portfolio["id"], "question": "我的分工？"})
    assert turn.status_code == 201
    client.get(f"/api/chat/{turn.json()['conversation_id']}/stream")

    data = snapshot(engine)
    file = tmp_path / "backup.json"
    assert write_backup(engine, file)["portfolio"] == 1
    with pytest.raises(FileExistsError):
        write_backup(engine, file)
    with pytest.raises(ValueError, match="独立库"):
        restore(engine, data)
    broken = deepcopy(data)
    broken["tables"]["message"][0]["conversation_id"] += 1000
    with pytest.raises(IntegrityError):
        restore(restore_target, broken)
    assert not any(snapshot(restore_target)["tables"].values())
    assert restore(restore_target, json.loads(file.read_text(encoding="utf-8")))["message"] == len(data["tables"]["message"])
    assert snapshot(restore_target) == data
    with pytest.raises(ValueError, match="已有数据"):
        restore(restore_target, data)
    assert snapshot(restore_target) == data


def test_restore_legacy_v1_into_current_schema(client, restore_target):
    assert client.post("/api/portfolios", json={"title": "旧版经历"}).status_code == 201
    document = snapshot(engine)
    document["version"] = 1
    document["tables"]["portfolio"][0].pop("removed_entries")
    assert restore(restore_target, document)["portfolio"] == 1
    assert snapshot(restore_target)["tables"]["portfolio"][0]["removed_entries"] == []


def test_restored_pending_attempt_cannot_execute(client, restore_target):
    portfolio = client.post("/api/portfolios", json={"title": "待处理经历"}).json()
    client.post("/api/chat", json={"portfolio_id": portfolio["id"], "question": "待回答问题"}).raise_for_status()
    original = snapshot(engine)
    restore(restore_target, original)
    original_attempt = original["tables"]["message"][0]["citations"][0]["portfolio_attempt_v1"]
    restored_attempt = snapshot(restore_target)["tables"]["message"][0]["citations"][0]["portfolio_attempt_v1"]
    assert original_attempt["status"] == "pending"
    assert restored_attempt["status"] == "interrupted"
    assert restored_attempt["id"] == original_attempt["id"]
    assert not restored_attempt["answer_id"]


def test_local_backup_download_check_restore(client, restore_target):
    def material(title, location):
        return {"id": str(uuid4()), "kind": "material", "title": title,
                "content": "已保存的摘录", "location": location}

    created = client.post("/api/portfolios", json={"title": "课程与竞赛", "entries": [
        material("实验一", "课设/a.ipynb"), material("实验二", "课设/a.ipynb"),
        material("报告", "D:/课程/报告.pdf"), material("网页", "https://example.org"), material("未登记", ""),
    ]})
    assert created.status_code == 201
    portfolio = created.json()
    linked = client.patch(f"/api/portfolios/{portfolio['id']}/source-locations", json={
        "revision": portfolio["revision"],
        "changes": {portfolio["entries"][0]["id"]: {"root": "新课程目录", "path": "a.ipynb"}},
    })
    assert linked.status_code == 200
    removed = client.post(f"/api/portfolios/{portfolio['id']}/entries/{portfolio['entries'][-1]['id']}/remove",
                          json={"revision": linked.json()["revision"]})
    assert removed.status_code == 200
    original = snapshot(engine)
    assert original["tables"]["portfolio"][0]["removed_entries"]
    invalid = deepcopy(original)
    row = invalid["tables"]["portfolio"][0]
    row["entries"].append(row["removed_entries"][0]["entry"])
    with pytest.raises(ValueError, match="编号重复"):
        validate_rows(invalid)
    headers = {"X-MindSight-Local": "backup", "Origin": "http://127.0.0.1:5173"}
    raw = dict(headers, **{"Content-Type": "application/octet-stream"})
    url = "/api/settings/backup"
    with TestClient(app, base_url="http://127.0.0.1:5173", client=("127.0.0.1", 1234)) as local:
        assert local.post(url + "/download").status_code == 403
        assert local.post(url + "/download", headers={**headers, "Origin": "https://example.org"}).status_code == 403
        assert local.post("http://example.org" + url + "/download", headers={"X-MindSight-Local": "backup"}).status_code == 403
        downloaded = local.post(url + "/download", headers=headers)
        assert downloaded.status_code == 200
        assert downloaded.headers["cache-control"] == "no-store"
        assert local.post(url + "/check", content=b"{", headers=raw).status_code == 422
        legacy_doc = deepcopy(original)
        legacy_doc["version"] = 1
        legacy_doc["tables"]["portfolio"][0].pop("removed_entries")
        assert validate_rows(legacy_doc)["portfolio"][0]["removed_entries"] == []
        legacy = json.dumps(legacy_doc).encode()
        preview = local.post(url + "/check", content=legacy, headers=raw).json()
        assert preview["created_at"] is None and preview["version"] == 1
        result = local.post(url + "/check", content=downloaded.content, headers=raw)
        assert result.status_code == 200
        report = result.json()
        assert report["counts"]["portfolio"] == 1
        assert [item["kind"] for item in report["materials"]] == ["relative", "absolute", "link"]
        assert report["materials"][0]["titles"] == ["实验一", "实验二"]
        assert not inspect(restore_target).get_table_names()
        params = {"database": restore_target.url.database, "fingerprint": report["fingerprint"]}
        def recover(content=downloaded.content, **changes):
            return local.post(url + "/restore", content=content, headers=raw, params=params | changes)
        assert recover(legacy).status_code == 409
        assert recover(database=engine.url.database).status_code == 422
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: recover(), range(2)))
        assert sorted(result.status_code for result in results) == [200, 422]
        result = next(result for result in results if result.status_code == 200)
        assert result.json()["database"] == restore_target.url.database
        assert recover().status_code == 422
        assert snapshot(restore_target) == original
        assert snapshot(engine) == original
