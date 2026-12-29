import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.models import Message
from app.schemas.chat import StdioChoice
from app.services import agent_service, course_reader_mcp as reader, stdio_registry as registry


def test_registry_discovery_identity_and_change(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "DB", tmp_path / "registry")
    cfg = dict(label="测试", root=str(tmp_path), command=sys.executable,
               args=["-I", "-X", "utf8", str(Path(reader.__file__))])
    first = registry.save(cfg)
    second = registry.save(cfg)
    aliases = []
    for row in registry.servers():
        tools = registry.discover(row["id"], row["version"])
        assert {t["name"] for t in tools} == {"search_text", "read_lines", "list_files"}
        t = next(t for t in tools if t["name"] == "search_text")
        choice = StdioChoice(server=row["id"], version=row["version"], tool=t["name"], signature=registry.fingerprint(t))
        grant, = registry.grants_for([choice])
        aliases.append(registry.alias(grant))
    assert first != second and aliases[0] != aliases[1]
    cfg["command"] = str(tmp_path / "missing.exe")
    registry.save(cfg, second, row["version"])
    with pytest.raises(registry.ToolChanged):
        registry.invoke(grant, {"keyword": "test"})
    changed = next(r for r in registry.servers() if r["id"] == second)
    assert not changed["tools"]
    with pytest.raises(ValueError, match="启动与握手"):
        registry.discover(second, changed["version"])


def test_course_directory_boundary(tmp_path, monkeypatch):
    root = tmp_path / "course"
    outside = tmp_path / "outside"
    for d in [root, outside]:
        d.mkdir()
    (outside / "same.py").write_text("EXTERIOR", "utf8")
    (root / "same.py").write_text("INTERIOR", "utf8")
    os.link(outside / "same.py", root / "hard.py")
    if os.name == "nt":
        subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(root / "link"), str(outside)], check=True)
    else:
        (root / "link").symlink_to(outside, target_is_directory=True)
    monkeypatch.setenv("MINDSIGHT_COURSE_ROOT", str(root))
    assert reader.list_files()["files"] == ["same.py"]
    assert reader.search_text("EXTERIOR")["hits"] == []
    assert reader.search_text("INTERIOR")["hits"] == [{"path": "same.py", "line": 1}]
    assert reader.read_lines("same.py", 1, 1)["lines"] == ["INTERIOR"]
    for path in ["../outside/same.py", str(outside / "same.py"), "link/same.py", "hard.py"]:
        with pytest.raises(ValueError):
            reader.read_lines(path, 1, 1)


@pytest.mark.parametrize("search_enabled", [True, False])
def test_ungranted_read_never_dispatched(client, db, monkeypatch, search_enabled):
    tool = dict(name="search_text", readonly=True, schema={"type":"object"}, description="搜索")
    grant = dict(server="local", version="one", label="阅读器", root="course", tool=tool)
    denied = registry.alias(dict(grant, tool=dict(tool, name="read_lines")))
    class Caller:
        supports_tool_roundtrip = True

        def chat_raw(self, messages, tools):
            offered = [t["function"]["name"] for t in tools]
            assert (registry.alias(grant) in offered) == search_enabled and denied not in offered
            if messages[-1]["role"] == "tool":
                assert "未授权" in messages[-1]["content"]
                return {"content": "已拦截"}
            return {"tool_calls": [{"function": {"name": denied, "arguments": {"path": "same.py", "start": 1, "end": 1}}}]}

    monkeypatch.setattr(agent_service, "get_llm", lambda: Caller())
    monkeypatch.setattr(registry, "current", lambda *a: {"tools": [tool]})
    monkeypatch.setattr(registry, "invoke", lambda *a: pytest.fail("启动了未勾选的服务"))
    turn = client.post("/api/chat", json={"question": "测试权限"}).json()
    if search_enabled:
        m = db.get(Message, turn["message_id"])
        m.citations = [*m.citations, {"stdio_grants": [grant]}]
        db.commit()
    frames = list(agent_service.stream_agent_answer(turn["conversation_id"], local_stdio=True))
    run = json.loads(frames[-1])["run"]
    step, = [s for s in run["steps"] if s["name"] == denied]
    assert step["status"] == "blocked" and "result" not in step


def test_network_client_cannot_register_or_start(client):
    assert client.get("/api/stdio", headers={"X-Mindsight-Local":"stdio"}).status_code == 403
