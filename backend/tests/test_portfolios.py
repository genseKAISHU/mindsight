from uuid import uuid4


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

