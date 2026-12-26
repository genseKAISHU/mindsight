import json
from uuid import UUID, uuid4

import pytest

from app.llm import LLMError
from app.services import agent_service, review_skill, scoped_chat


def ref(source, line=1):
    return f"S{source}B{line}"


def row(status, refs):
    return dict(claim="报告称有筛选", finding="核对计数范围", status=status, refs=refs)


class Example:
    def __init__(self, output):
        self.output = output

    def chat_structured(self, messages, schema, limit):
        return self.output

    def chat_brief(self, messages, limit):
        return "评分" if limit == 40 else self.output


@pytest.mark.parametrize("output,error", [
    ("无效格式", "review_format"),
    (json.dumps([row("有依据", [ref(1)])]), "review_roles"),
    (json.dumps([row("待确认", [ref(2, 5)])]), "review_reference"),
    (json.dumps([row("待确认", [ref(3)])]), "review_reference"),
])
def test_reject_invalid_output(output, error):
    sources = [dict(source_id=i, title="同名", content="1  评分") for i in ("a","b")]
    with pytest.raises(LLMError) as exc:
        review_skill.generate_draft(Example(output), "核对", sources, "a")
    assert exc.value.code == error


def test_review_lifecycle(client, db, monkeypatch):
    materials = [dict(id=str(uuid4()), title="同名.txt", content=s) for s in ["评分报告","评分源码"]]
    task = dict(skill="material_review", version=1, primary_id=materials[0]["id"])
    payload = dict(question="核对评分", materials=materials, task=task)
    assert client.post("/api/chat", json={**payload,"materials":materials[:1]}).status_code == 422
    assert client.post("/api/chat", json={**payload,"task":{**task,"primary_id":str(uuid4())}}).status_code == 422
    model = Example(json.dumps([row("有依据",[ref(1),ref(2)]),row("待确认",[ref(1)])]))
    monkeypatch.setattr(scoped_chat, "get_llm", lambda **_:model)
    t = client.post("/api/chat",json=payload).json()
    cid, mid, aid = t["conversation_id"], t["message_id"], t["attempt_id"]
    history = f"/api/conversations/{cid}"
    path = history + f"/messages/{mid}"
    def stream(a):
        return agent_service.stream_agent_answer(cid,question_id=mid,attempt_id=UUID(a))
    gen = stream(aid)
    for frame in gen:
        if json.loads(frame).get("name") == "review":
            break
    db.rollback()
    client.post(path+f"/attempts/{aid}/stop").raise_for_status()
    assert all(json.loads(f).get("type") != "done" for f in gen)
    db.rollback()
    a2 = client.post(path+"/retry",json={"previous_attempt_id":aid}).json()["attempt_id"]
    assert any(json.loads(f).get("type") == "done" for f in list(stream(a2)))
    db.rollback()
    msg = client.get(history).json()["messages"][0]
    assert msg["task"] == task and msg["attempts"][0]["draft"] is None
    draft = msg["attempts"][1]["draft"]
    changes = [{k:v for k,v in r.items() if k!="refs"} for r in draft["rows"]]
    changes[0]["finding"]="人工核实的记录数"
    changes[1]["included"]=False
    edit = path+f"/attempts/{a2}/review"
    assert client.put(edit,json=dict(revision=1,rows=changes)).json()["revision"] == 2
    assert client.put(edit,json=dict(revision=1,rows=changes)).status_code == 409
    db.rollback()
    saved = client.get(history).json()["messages"][0]["attempts"][1]["draft"]
    assert saved["original"] == draft["original"] and saved["rows"][0]["finding"] == changes[0]["finding"]
    content = client.get(edit+"/preview?revision=2").json()["content"]
    assert changes[0]["finding"] in content and "待确认" not in content
    doc = client.post("/api/portfolios", json={"title":"课程"}).json()
    url = edit + f"/archive/{doc['id']}?revision=2"
    assert client.post(url).json()["source_id"] == client.post(url).json()["source_id"]
    assert client.delete(history+"/materials-session").status_code == 204
    entries = client.get(f"/api/portfolios/{doc['id']}").json()["entries"]
    assert [e["content"] for e in entries] == [content]
    assert "评分报告" in content and "评分源码" in content
