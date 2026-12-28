from app.models import Conversation, Message


def test_answer_selection_is_scoped_and_exported(client, db):
    doc = client.post('/api/portfolios',json={"title":"课程模拟验收","categories":["course"]}).json()
    other = client.post('/api/portfolios',json={"title":"真实课程"}).json()
    conv = Conversation(portfolio_id=doc["id"])
    db.add(conv)
    db.flush()
    source = dict(source_id="be66f375-8786-4fcc-95ab-de37077bd01e", title="实验",content=
                  "8  本人核对版本：D:/private/model.ipynb · 提交版\n25  本人补充分工：模拟评估\n19  Test Accuracy: 0.8323")
    msg = Message(conversation_id=conv.id,role="assistant",content="可用于简历的表述（按本人确认范围）：模拟原句。 [1] 版本第 8 行，分工第 25 行，输出第 19 行。",citations=[source])
    db.add(msg)
    db.commit()
    path=f"/api/conversations/{conv.id}/messages/{msg.id}/resume-selections"
    body=dict(option=0,original="模拟原句。",text="改写",reviewed=True)
    assert client.get(path).json()["choices"][0]["evidence"][2]["line"]==19
    assert client.post(path,json={**body,"portfolio_id":other["id"]}).status_code==422
    assert client.post(path,json={**body,"original":"旁边的文字"}).status_code==422
    assert client.post(path,json=body).json()["created"] is True
    assert client.post(path,json=body).json()["created"] is False
    assert client.post(path,json={**body,"text":"不同版本"}).status_code==409
    url="/api/portfolios/"+str(doc["id"])
    saved=client.get(url).json()
    assert len(saved["candidates"])==1
    assert client.put(url,json=saved).status_code==200
    saved=client.get(url).json()
    md=client.post(url+"/markdown",json={"revision":saved["revision"],"candidate_indices":[0]}).json()["markdown"]
    assert "模拟验收 · 简历草稿" in md and "Test Accuracy: 0.8323" in md and "D:/private" not in md
    saved["candidates"][0]["answer_origin"]["simulation"]=False
    assert client.put(url,json=saved).status_code==409
    assert client.get("/api/portfolios/"+str(other["id"])).json()["candidates"]==[]
