from uuid import uuid4


def test_removed_entries_are_reversible_without_reverting_other_edits(client):
    material = {"id": str(uuid4()), "kind": "material", "title": "串口", "content": "交付版片段", "location": "Core/main.c"}
    note = {"id": str(uuid4()), "kind": "note", "title": "分工", "content": "最初记录", "location": ""}
    doc = client.post("/api/portfolios", json={"title": "竞赛", "entries": [material, note]}).json()
    url = f"/api/portfolios/{doc['id']}"
    position = {"root": "迁移目录", "path": "Core/main.c"}
    doc = client.patch(url + "/source-locations", json={
        "revision": doc["revision"], "changes": {material["id"]: position},
    }).json()
    source = url + f"/entries/{material['id']}"
    assert client.get(source + "/status").json() == {"status": "active"}
    # 旧客户端整份 PUT 省略一个条目，也要记录移除。
    removed = client.put(url, json={**doc, "entries": [note]}).json()
    item = removed["removed_entries"][0]
    assert item["entry"] == dict(material, current_location=position)
    assert client.get(source + "/status").json() == {"status": "removed"}
    assert client.post(url + "/organize", json={"revision": removed["revision"], "question": "整理", "sources": [material]}).status_code == 409
    assert client.put(url, json={**removed, "entries": [material, note]}).status_code == 409
    assert client.post(source + "/restore", json={"revision": doc["revision"]}).status_code == 409
    edited = client.put(url, json={**removed, "entries": [dict(note, content="后来补记")]}).json()
    restored = client.post(source + "/restore", json={"revision": edited["revision"]}).json()
    assert restored["entries"] == [item["entry"], dict(note, content="后来补记")]
    assert restored["removed_entries"] == []
    assert client.post(source + "/restore", json={"revision": restored["revision"]}).json()["revision"] == restored["revision"]
    again = client.post(source + "/remove", json={"revision": restored["revision"]}).json()
    assert again["entries"] == [dict(note, content="后来补记")]
    assert again["removed_entries"][0]["entry"] == item["entry"]


def test_markdown_exports_checked_saved_content_and_historical_sources(client):
    note = {"id": str(uuid4()), "kind": "note", "title": "分工", "content": "两人共同负责。\n```"}
    hidden = {"id": str(uuid4()), "kind": "note", "title": "其他", "content": "未选中的内容"}
    source = {"source_id": str(uuid4()), "source_title": "固件", "text": "共同调试 [1]。", "purpose": "resume",
              "revision": 1, "excerpt": "D:/内部/main.c · L2–3\n发送串口数据"}
    doc = client.post("/api/portfolios", json={"title": "服务外包", "entries": [note, hidden], "candidates": [source]}).json()
    url = f"/api/portfolios/{doc['id']}/markdown"
    options = {"revision": doc["revision"], "entry_ids": [note["id"]], "candidate_indices": [0]}
    result = client.post(url, json=options)
    assert result.status_code == 200
    markdown = result.json()["markdown"]
    assert "两人共同负责。" in markdown and "````text" in markdown
    assert "共同调试 [1]。" in markdown and "L2–3\n发送串口数据" in markdown
    assert "当前来源已移除" in markdown and "未选中的内容" not in markdown and "D:/内部" not in markdown
    assert "D:/内部/main.c" in client.post(url, json={**options, "paths": True}).json()["markdown"]
    assert client.post(url, json={**options, "revision": doc["revision"] + 1}).status_code == 409
    assert client.post(url, json={**options, "candidate_indices": [1]}).status_code == 422


def test_source_relink_keeps_history_and_survives_legacy_save(client, db):
    from app.models.conversation import Message

    material = {"id": str(uuid4()), "kind": "material", "title": "交付源码",
                "location": "交付工程/Core/Src/main.c", "content": "交付工程/Core/Src/main.c · L155–166\n串口代码"}
    doc = client.post("/api/portfolios", json={"title": "服务外包", "entries": [material]}).json()
    turn = client.post("/api/chat", json={"portfolio_id": doc["id"], "question": "原件在哪？"}).json()
    url = f"/api/conversations/{turn['conversation_id']}"
    citation = {"portfolio_id": doc["id"], "source_id": material["id"], "revision": doc["revision"],
                "title": material["title"], "content": material["content"]}
    db.add(Message(conversation_id=turn["conversation_id"], role="assistant", content="见原件 [1]", citations=[citation]))
    db.commit()
    endpoint = f"/api/portfolios/{doc['id']}/source-locations"
    target = {"root": "迁移后的竞赛", "path": "交付工程/Core/Src/main.c"}
    def patch(revision=doc["revision"], changes=None):
        return client.patch(endpoint, json={"revision": revision, "changes": changes or {material["id"]: target}})
    assert patch(changes={str(uuid4()): target}).status_code == 422
    assert patch(changes={material["id"]: dict(target, path="Core/../main.c")}).status_code == 422
    assert client.get(f"/api/portfolios/{doc['id']}").json()["entries"] == [material]
    linked = patch().json()
    assert linked["entries"] == [dict(material, current_location=target)]
    assert client.get(url).json()["messages"][-1]["citations"] == [citation]
    assert patch().status_code == 409
    assert patch(revision=linked["revision"]).json()["revision"] == linked["revision"]
    linked["entries"] = [material]
    assert client.put(f"/api/portfolios/{doc['id']}", json=linked).json()["entries"] == [dict(material, current_location=target)]


def test_organize_uses_selected_snapshots_and_does_not_save(client, monkeypatch):
    from types import SimpleNamespace
    from app.routers import portfolios
    from app.llm import LLMError

    saved = {"id": str(uuid4()), "kind": "note", "title": "分工", "content": "两人共同调试设备。"}
    file = {"id": str(uuid4()), "kind": "material", "title": "main.c", "content": "串口发送", "location": "设备/main.c"}
    doc = client.post("/api/portfolios", json={"title": "竞赛", "entries": [saved]}).json()
    url = f"/api/portfolios/{doc['id']}/organize"
    payload = {"revision": doc["revision"], "question": "我做了什么？", "sources": [saved, file]}
    requests = []
    def complete(messages):
        requests.append(messages)
        return "两人共同调试设备 [1]。\n\n代码显示串口发送 [2]，作者待确认。"
    monkeypatch.setattr(portfolios, "get_llm", lambda: SimpleNamespace(chat_complete=complete))
    response = client.post(url, json=payload)
    assert response.status_code == 200
    assert response.json()["additional_sources"][0]["excerpt"] == "串口发送"
    assert "设备/main.c" in requests[0][1]["content"]
    assert client.get(f"/api/portfolios/{doc['id']}").json()["entries"] == [dict(saved, location="")]
    assert client.post(url, json={**payload, "revision": doc["revision"] + 1}).status_code == 409
    assert client.post(url, json={**payload, "sources": [saved, saved]}).status_code == 422
    monkeypatch.setattr(portfolios, "get_llm", lambda: SimpleNamespace(chat_complete=lambda _: "没有引用"))
    assert client.post(url, json=payload).status_code == 502
    monkeypatch.setattr(portfolios, "get_llm", lambda: SimpleNamespace(chat_complete=lambda _: "错误引用 [3]"))
    assert client.post(url, json=payload).status_code == 502
    monkeypatch.setattr(portfolios, "get_llm", lambda: SimpleNamespace(chat_complete=lambda _: "有依据 [1]。\n\n无依据。"))
    assert client.post(url, json=payload).status_code == 502
    def fail(_):
        raise LLMError("断线")
    monkeypatch.setattr(portfolios, "get_llm", lambda: SimpleNamespace(chat_complete=fail))
    assert client.post(url, json=payload).status_code == 503


def test_keep_personal_note_once_and_only_in_own_conversation(client):
    doc = client.post("/api/portfolios", json={"title": "竞赛"}).json()
    def ask(text):
        return client.post("/api/chat", json={"portfolio_id": doc["id"], "question": text}).json()
    turn = ask("我和队友一起调试传感器。")
    other = ask("另一次讨论")
    def address(cid):
        return f"/api/conversations/{cid}/messages/{turn['message_id']}/note"
    assert client.post(address(other["conversation_id"])).status_code == 404
    for _ in range(2):
        assert client.post(address(turn["conversation_id"])).status_code == 200
    saved = client.get(f"/api/portfolios/{doc['id']}").json()
    assert saved["revision"] == doc["revision"] + 1
    assert [e["content"] for e in saved["entries"]] == ["我和队友一起调试传感器。"]


def test_folder_plan_respects_numbered_catalog(client, monkeypatch):
    from types import SimpleNamespace
    from app.routers import portfolios
    doc = client.post("/api/portfolios", json={"title": "比赛"}).json()
    files = [{"number": True}, {"number": 2}, {"number": 1, "keyword": "UART"}, {"number": 1}]
    model = SimpleNamespace(chat_raw=lambda *a, **kw: {"tool_calls": [{"function": {
        "name": "inspect_files", "arguments": {"files": files}}}]})
    monkeypatch.setattr(portfolios, "get_llm", lambda: model)
    response = client.post(f"/api/portfolios/{doc['id']}/inspect-folder",
                           json={"paths": ["设备/main.c"], "question": "找串口"})
    assert response.json() == {"files": [{"number": 1, "keyword": "UART"}]}


def test_folder_second_round_uses_observed_content_and_allows_no_more_files(client, monkeypatch):
    from types import SimpleNamespace
    from app.routers import portfolios
    doc = client.post("/api/portfolios", json={"title": "课程"}).json()
    captured = []
    def select(messages, **_):
        captured.append(messages)
        return {"tool_calls": []}
    monkeypatch.setattr(portfolios, "get_llm", lambda: SimpleNamespace(chat_raw=select))
    payload = {"question": "复习", "paths": ["讲义.pdf"], "limit": 2,
               "observed": [{"path": "实验.ipynb", "excerpt": "学习率影响参数更新"}]}
    response = client.post(f"/api/portfolios/{doc['id']}/inspect-folder", json=payload)
    assert response.status_code == 200 and response.json() == {"files": []}
    assert "学习率影响参数更新" in captured[0][1]["content"]
    assert client.post(f"/api/portfolios/{doc['id']}/inspect-folder", json={**payload, "limit": 5}).status_code == 422


def test_portfolio_workflow(client):
    source = {"id": str(uuid4()), "kind": "note", "title": "调试复盘", "content": "我负责设备联调。"}
    material = {"id": str(uuid4()), "kind": "material", "title": "源码", "content": "决赛版本", "location": "D:/robot"}
    created = client.post("/api/portfolios", json={
        "title": "智能车", "categories": ["research", "project"], "entries": [source, material]
    })
    assert created.status_code == 201
    doc = created.json()
    url = f"/api/portfolios/{doc['id']}"
    assert client.get(url).json()["entries"] == [dict(source, location=""), material]
    assert client.get("/api/portfolios").json()[0]["categories"] == ["research", "project"]
    req = {"source_id": source["id"], "purpose": "resume", "revision": doc["revision"]}
    result = client.post(url + "/draft", json=req).json()
    assert result["source_id"] == source["id"] and result["text"]
    assert client.post(url + "/draft", json=dict(req, source_id=str(uuid4()))).status_code == 404
    doc["draft"] = result["text"]
    assert client.put(url, json=doc).status_code == 200
    assert client.put(url, json=doc).status_code == 409
    assert client.post(url + "/draft", json=req).status_code == 409
    assert client.get(url).json()["draft"] == result["text"]


def test_minimal_portfolio_and_validation(client):
    assert client.post("/api/portfolios", json={"title": "  "}).status_code == 422
    assert client.post("/api/portfolios", json={"title": "课程设计"}).json()["entries"] == []


def test_evidence_survives_rename_and_legacy_save(client):
    entry = {"id": str(uuid4()), "kind": "note", "title": "联调记录", "content": "首轮仍有四项待复测"}
    doc = client.post("/api/portfolios", json={"title": "竞赛", "entries": [entry]}).json()
    url = f"/api/portfolios/{doc['id']}"
    candidate = client.post(url + "/draft", json={
        "source_id": entry["id"], "purpose": "review", "revision": doc["revision"]
    }).json()
    assert candidate["excerpt"] == entry["content"]
    doc["candidates"] = [candidate]
    doc["entries"][0].update(title="测试记录", content="已完成复测")
    updated = client.put(url, json=doc).json()
    updated.pop("candidates")
    updated["draft"] = "旧版自由文本"
    saved = client.put(url, json=updated).json()
    assert saved["candidates"] == [candidate]
    assert saved["entries"][0]["id"] == candidate["source_id"]
    other = client.post("/api/portfolios", json={"title": "课程实验"}).json()
    assert client.post(f"/api/portfolios/{other['id']}/draft", json={
        "source_id": entry["id"], "purpose": "resume", "revision": other["revision"]
    }).status_code == 404

def test_multi_source_draft_keeps_snapshot_order_and_rejects_bad_citation(client, monkeypatch):
    from app.routers import portfolios
    from types import SimpleNamespace

    entries = [dict(id=str(uuid4()), kind=k, title=t, content=t) for k,t in
               [("note", "两人共同调试"), ("material", "串口发送")]]
    doc = client.post("/api/portfolios", json={"title":"参赛", "entries":entries}).json()
    url = f"/api/portfolios/{doc['id']}"
    payload = dict(source_id=entries[0]["id"], additional_source_ids=[entries[1]["id"]],
                   revision=doc["revision"], purpose="resume")
    answer = "共同调试[1]。"
    monkeypatch.setattr(portfolios, "get_llm", lambda: SimpleNamespace(chat_complete=lambda _: answer))
    candidate = client.post(url + "/draft", json=payload).json()
    assert "相关工程材料：串口发送 [2]" in candidate["text"]
    assert candidate["additional_sources"][0]["excerpt"] == "串口发送"
    doc["entries"][1]["content"] = "修改后的说明"
    doc["candidates"] = [candidate]
    assert client.put(url, json=doc).json()["candidates"] == [candidate]
    payload["revision"] += 1
    answer = "共同调试[1]。\n\n未提供依据。"
    assert client.post(url + "/draft", json=payload).status_code == 502
    answer = "不存在的来源[3]。"
    assert client.post(url + "/draft", json=payload).status_code == 502

def test_ollama_retries_when_only_thinking_was_returned(monkeypatch):
    from app.llm.ollama_provider import OllamaProvider

    provider = OllamaProvider()
    calls = []
    def reply(payload):
        calls.append(payload)
        return {"content": "草稿正文"} if payload.get("think") is False else {"content": "", "thinking": "…"}
    monkeypatch.setattr(provider, "_post_chat", reply)
    assert provider.chat_complete([{"role": "user", "content": "整理草稿"}]) == "草稿正文"
    assert len(calls) == 2 and calls[1]["think"] is False
