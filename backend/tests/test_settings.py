"""M8 设置模块测试: 配置读写 / 热生效 / 导入导出 / 连通性(mock)。"""

import pytest

import app.main  # noqa: F401
from app.main import app

try:
    from app.routers import settings as settings_router

    if not any(getattr(r, "path", "") == "/api/settings" for r in app.routes):
        app.include_router(settings_router.router)
except Exception:  # pragma: no cover
    pass


@pytest.fixture(autouse=True)
def _mock_env(monkeypatch, tmp_path):
    """测试写临时 .env,provider 用 mock,不碰真实配置文件。"""
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("CHROMA_MODE", "ephemeral")
    fake_env = tmp_path / ".env"
    fake_env.write_text("LLM_PROVIDER=mock\nOLLAMA_MODEL=my-qwen-test\n", encoding="utf-8")
    monkeypatch.setattr(settings_service_module(), "ENV_PATH", fake_env)
    yield fake_env
    # teardown: 清理 update_settings 的 _live_apply 全局污染
    import os

    from app.llm import _instances

    os.environ["LLM_PROVIDER"] = "mock"
    _instances.clear()


def settings_service_module():
    from app.services import settings_service

    return settings_service


def test_read_settings(client):
    r = client.get("/api/settings")
    assert r.status_code == 200
    body = r.json()
    assert body["provider"] == "mock"
    assert "ollama_base_url" in body
    assert "openai_api_key_set" in body


def test_update_settings_writes_env_and_lives(client, _mock_env):
    r = client.put(
        "/api/settings",
        json={"provider": "ollama", "ollama_model": "test-model-x", "ollama_embed_model": "bge-m3"},
    )
    assert r.status_code == 200
    assert r.json()["provider"] == "ollama"
    # .env 落盘且保留了原有键
    text = _mock_env.read_text(encoding="utf-8")
    assert "OLLAMA_MODEL=test-model-x" in text
    assert "LLM_PROVIDER=ollama" in text
    # 热生效: 进程 env 已更新
    import os

    assert os.environ["OLLAMA_MODEL"] == "test-model-x"


def test_update_settings_bad_provider(client):
    r = client.put("/api/settings", json={"provider": "gpt5-secret"})
    assert r.status_code == 422


def test_connectivity_mock(client):
    r = client.post("/api/settings/test", json={"provider": "mock"})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["steps"][0]["name"] == "mock 模式"


def test_ollama_probe_does_not_change_running_provider(client, monkeypatch):
    from app import llm
    from app.services import settings_service
    original = llm.get_llm()
    original_live_apply = settings_service._live_apply
    def forbidden(*args, **kwargs):
        raise AssertionError("探测期间不能改变运行配置")
    monkeypatch.setattr(settings_service, "_live_apply", forbidden)
    result = client.post("/api/settings/test", json={"provider": "ollama",
        "ollama_base_url": "http://127.0.0.1:1", "ollama_model": "synthetic"}).json()
    assert not result["ok"]
    assert llm.get_llm() is original
    monkeypatch.setattr(settings_service, "_live_apply", original_live_apply)


def test_export_and_import_roundtrip(client, db):
    client.post("/api/cards", json={"type": "mood", "content": "导出测试的第一张卡片内容", "mood": "平静", "tag_names": ["测试"]})
    client.post("/api/cards", json={"type": "note", "content": "导出测试的知识卡片内容", "tag_names": ["AI"]})

    r = client.get("/api/settings/export.md")
    assert r.status_code == 200
    md = r.text
    assert "### [心情]" in md and "### [知识]" in md
    assert "情绪: 平静" in md and "#测试" in md

    before = client.get("/api/stats/summary").json()["total_cards"]
    r2 = client.post("/api/settings/import", json={"content": md})
    assert r2.status_code == 201
    result = r2.json()
    assert result["imported"] == 2
    after = client.get("/api/stats/summary").json()["total_cards"]
    assert after == before + 2


def test_import_bad_content(client):
    r = client.post("/api/settings/import", json={"content": "没有任何卡片头的普通文本"})
    assert r.status_code == 201
    assert r.json() == {"imported": 0, "skipped": 0}
