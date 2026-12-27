def test_inventory_checkpoint(client):
    start = client.post("/api/course-inventories", json={
        "question":"我做过哪些实验", "rows":[{"number":n,"title":"识别","reports":[n+".doc"]} for n in ("5.1","5.2")],
        "notebooks":["a.ipynb"]}).json()
    cid, mid = start["conversation_id"], start["message_id"]
    url = f"/api/course-inventories/{cid}/{mid}/rows/0"
    result = {"report_note":"报告要求截图","screenshot":True,"findings":[]}
    assert client.put(url,json=result).status_code == 200
    assert client.put(url,json=result).status_code == 200
    assert client.put(url,json={**result,"screenshot":False}).status_code == 409
    rows = client.get(f"/api/conversations/{cid}").json()["messages"][-1]["citations"][0]["course_inventory"]["rows"]
    assert rows[0]["result"] == result and "result" not in rows[1]
