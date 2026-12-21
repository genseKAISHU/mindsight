import json
from copy import deepcopy
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from app.database import engine
from app.services.database_backup import restore, snapshot, write_backup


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
    assert client.post("/api/chat", json={"portfolio_id": portfolio["id"], "question": "我的分工？"}).status_code == 201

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
    assert restore(restore_target, json.loads(file.read_text(encoding="utf-8")))["message"] == 1
    assert snapshot(restore_target) == data
    with pytest.raises(ValueError, match="已有数据"):
        restore(restore_target, data)
    assert snapshot(restore_target) == data
