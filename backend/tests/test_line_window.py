import json

import pytest

from app.models import Message
from app.services import agent_service, line_window, stdio_registry as registry


@pytest.mark.parametrize("phrase,hit,expected", [
    ("命中行及后 3 行", 23, (23, 26)),
    ("命中行前后各一行", 17, (16, 18)),
    ("命中行和之前两行", 2, (1, 2)),
    ("命中行及前十二行", 40, None),
])
def test_window_arithmetic(phrase, hit, expected):
    question = "搜索 xyz，读" + phrase
    search = dict(arguments={"keyword":"xyz"}, result={"hits":[dict(path="other.md", line=hit)]})
    proposed = dict(path="other.md", start=10, end=13)
    audit = line_window.check(line_window.requested_window(question), question, [search], proposed)
    actual = audit["executed"]
    assert ((actual["start"], actual["end"]) if actual else None) == expected
    if expected:
        assert line_window.check(line_window.requested_window(question), question, [search], actual)["decision"] == "matched"
    if hit == 2:
        assert "文件开头" in audit["reason"]
    assert line_window.requested_window("看看命中附近几行") is None


@pytest.mark.parametrize("case", ["correct", "multiple", "different_file", "search_only", "unrelated_service"])
def test_actual_dispatch(client, db, monkeypatch, case):
    descriptors = [dict(name=n, readonly=True, schema={"type":"object"}, description=n)
                   for n in ("search_text", "read_lines")]
    grants = [dict(server="reader", version="one", label="只读", root="course", tool=t) for t in descriptors]
    search_name, read_name = map(registry.alias, grants)
    proposed = dict(path="other.py" if case == "different_file" else "code.py", start=463, end=466)
    received = []

    class Model:
        supports_tool_roundtrip = True

        def chat_raw(self, messages, tools):
            if messages[-1]["role"] == "user":
                name, args = search_name, {"keyword":"xyz"}
            elif messages[-1].get("name") == search_name:
                name, args = read_name, proposed
            else:
                return {"content": "已处理"}
            return {"tool_calls":[{"function":{"name":name, "arguments":args}}]}

    def invoke(grant, args):
        if grant["tool"]["name"] == "search_text":
            hits = [dict(path="code.py", line=464)]
            if case == "multiple":
                hits.append(dict(path="more.py", line=31))
            return {"hits": hits, "truncated":False}, False
        received.append(args)
        return dict(path=args["path"], start=args["start"], end=args["end"],
                    lines=["原文"] * (args["end"] - args["start"] + 1)), False

    monkeypatch.setattr(agent_service, "get_llm", lambda: Model())
    config = {} if case == "unrelated_service" else registry.course_reader_config()
    monkeypatch.setattr(registry, "current", lambda *a: dict(config, tools=descriptors))
    monkeypatch.setattr(registry, "invoke", invoke)
    turn = client.post("/api/chat", json={"question":"搜索 xyz，读命中行和之前两行"}).json()
    m = db.get(Message, turn["message_id"])
    m.citations = [*m.citations, {"stdio_grants": grants[:1] if case == "search_only" else grants}]
    db.commit()
    frames = list(agent_service.stream_agent_answer(turn["conversation_id"], local_stdio=True))
    run = json.loads(frames[-1])["run"]
    step, = [s for s in run["steps"] if s["name"] == read_name]
    if case == "correct":
        assert received == [dict(path="code.py", start=462, end=464)]
        assert step["window_check"]["proposed"] == proposed
        assert step["arguments"] == received[0] and step["window_check"]["decision"] == "corrected"
    elif case == "unrelated_service":
        assert received == [proposed] and "window_check" not in step
    else:
        assert received == [] and step["status"] == "blocked"


def test_ambiguous_search_or_range_never_selects_a_file_by_model_guess():
    proposed = dict(path="a.md", start=4, end=7)
    search = {"arguments": {"keyword": "hello world"}, "result": {"hits": [
        {"path": "a.md", "line": 9}, {"path": "b.md", "line": 6}]}}
    question = "搜索 hello world，读取命中行及后两行"
    def review(q, searches):
        return line_window.check(line_window.requested_window(q), q, searches, proposed)
    assert review(question, [search])["executed"] is None
    selected = question + "，选择 a.md:9"
    assert review(selected, [search])["executed"] == dict(path="a.md", start=9, end=11)
    assert review(selected, [])["executed"] is None
    assert review(selected, [{**search, "arguments": {"keyword": "hello"}}])["executed"] is None
    assert review(selected, [{**search, "result": {**search["result"], "truncated": True}}])["executed"] is None
    assert review(selected + "或前一行", [search])["executed"] is None
