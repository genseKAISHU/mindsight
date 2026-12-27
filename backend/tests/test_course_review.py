from uuid import uuid4


def test_legacy_review_archive(client):
    start = client.post("/api/course-inventories", json={"question":"整理", "rows":[
        {"number":n,"title":"对照实验","reports":[n+".doc"]} for n in ("1","2")],
        "notebooks":["a.ipynb","other.ipynb"]}).json()
    cid, mid = start["conversation_id"], start["message_id"]
    path = f"/api/course-inventories/{cid}/{mid}"
    for i in range(2):
        client.put(path+f"/rows/{i}",json={"report_note":"报告","screenshot":True,"findings":[
            {"path":"a.ipynb","matched":False,"reason":"版本待定","excerpt":"已保存的候选输出"}]}).raise_for_status()
    review = path + "/review"
    assert client.get(review+"/preview?revision=0").status_code == 422
    edits = {"0":{"reviewed":True,"included":True,"versions":{"other.ipynb":"提交版"},
                  "contribution":"本人确认的测试分工"},
             "1":{"reviewed":True,"included":True,"evidence":["a.ipynb"]}}
    assert client.put(review,json={"revision":0,"rows":{"0":{"versions":{"外部.ipynb":"参考版"}}}}).status_code == 422
    client.put(review,json={"revision":0,"rows":edits}).raise_for_status()
    assert client.put(review,json={"revision":0,"rows":edits}).status_code == 409
    data=client.get(review+"/preview?revision=1").json()
    one,two=data["entries"]
    assert "未读取此文件的结果" in one["content"] and "本人确认的测试分工" in one["content"]
    assert "已保存的候选输出" not in one["content"] and "待归属候选" in two["content"]
    target={"title":"测试课程","request_id":str(uuid4()),"revision":1,"preview_id":data["preview_id"]}
    assert client.post(review+"/archive",json={**target,"preview_id":"0"*64}).status_code==409
    res=client.post(review+"/archive",json=target).json()
    assert res["added"]==2 and client.post(review+"/archive",json=target).json()=={**res,"added":0}
    url=f"/api/portfolios/{res['portfolio_id']}"
    doc=client.get(url).json()
    doc["entries"][1]["content"]+="\n保留人工修改"
    client.put(url,json=doc).raise_for_status()
    before=client.get(url).json()
    conflict=client.post(review+"/archive",json=target)
    assert conflict.status_code==409 and "保留人工修改" in conflict.json()["detail"]
    assert client.get(url).json()==before
