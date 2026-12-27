import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services import directory_selection as directory


def test_budget_and_rejected_index(monkeypatch):
    names = ["课程实验" * 60 + str(i) for i in range(24)]
    page = directory.DirectoryPage(question="整理论文" * 200, branch="课程", names=names)
    output = "[1]"
    def chat(messages, schema, limit):
        assert len(messages[1]["content"].encode("utf8")) < 4000
        return output
    monkeypatch.setattr(directory, "get_llm", lambda **_: SimpleNamespace(chat_structured=chat))
    result = directory.choose(page)
    assert result["choices"] == [1] and result["shown"] < len(names)
    output = json.dumps([result["shown"] + 1])
    with pytest.raises(HTTPException) as err:
        directory.choose(page)
    assert err.value.status_code == 502


def test_no_remote_provider(monkeypatch):
    monkeypatch.setattr(directory, "read_chat_config", lambda: SimpleNamespace(provider="openai_compat"))
    with pytest.raises(HTTPException) as err:
        directory.choose(directory.DirectoryPage(question="整理", branch="", names=["课程.docx"]))
    assert err.value.status_code == 409

def test_archive_inspect_limits_long_paths_before_asking_model(client, monkeypatch):
    from app.routers import portfolios
    doc = client.post("/api/portfolios", json={"title": "课程资料"}).json()
    paths = ["课程项目/" * 60 + str(i) + ".md" for i in range(120)]
    def chat(messages, **kwargs):
        context = json.loads(messages[-1]["content"])
        assert len(json.dumps(context["待选文件"], ensure_ascii=False).encode()) <= 2400
        return {"tool_calls": [{"function": {"name": "inspect_files", "arguments": {
            "files": [{"number": 120}, {"number": 1}]}}}]}
    monkeypatch.setattr(portfolios, "get_llm", lambda: SimpleNamespace(chat_raw=chat))
    data = client.post(f"/api/portfolios/{doc['id']}/inspect-folder", json={"question": "整理", "paths": paths}).json()
    assert data["shown"] < 120 and data["files"] == [{"number": 1, "keyword": ""}]
