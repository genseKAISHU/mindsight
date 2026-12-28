"""课程目录清单：先持久化目录，再逐行提交证据，重复提交不覆盖历史。"""
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Conversation, Message
from app.llm import LLMError, local_models
from app.schemas.chat import LocalModelChoice

router = APIRouter(prefix="/api/course-inventories")
PathText = Annotated[str, Field(min_length=1, max_length=2048)]


class Experiment(BaseModel):
    number: str = Field(max_length=40)
    title: str = Field(max_length=300)
    reports: list[PathText] = Field(min_length=1, max_length=50)


class Inventory(BaseModel):
    local_model: LocalModelChoice | None = None
    question: str = Field(min_length=1, max_length=2000)
    rows: list[Experiment] = Field(min_length=1, max_length=200)
    notebooks: list[PathText] = Field(max_length=2000)


class Finding(BaseModel):
    path: PathText
    matched: bool
    reason: str = Field(max_length=1800)
    excerpt: str = Field(max_length=6000)


class Result(BaseModel):
    report_note: str = Field(max_length=1600)
    screenshot: bool
    findings: list[Finding] = Field(max_length=3)


@router.post("")
def create(payload: Inventory, db: Session = Depends(get_db)):
    policy = None
    if choice := payload.local_model:
        try:
            local_models(choice.model, think=choice.think)
        except LLMError as exc:
            raise HTTPException(422, str(exc)) from exc
        policy = [{"local_model": choice.model_dump()}]
    conv = Conversation()
    db.add(conv)
    db.flush()
    db.add(Message(conversation_id=conv.id, role="user", content=payload.question, citations=policy))
    db.flush()
    doc = payload.model_dump(exclude={"question", "local_model"})
    msg = Message(conversation_id=conv.id, role="assistant", content="课程实验清单", citations=[{"course_inventory":doc}])
    db.add(msg)
    db.commit()
    return {"conversation_id":conv.id, "message_id":msg.id}


@router.put("/{cid}/{mid}/rows/{index}")
def record(cid: int, mid: int, index: int, payload: Result, db: Session = Depends(get_db)):
    msg = db.get(Message, mid, with_for_update=True)
    if not msg or msg.conversation_id != cid or msg.role != "assistant" or not msg.citations or "course_inventory" not in msg.citations[0]:
        raise HTTPException(404, "清单不存在")
    doc = msg.citations[0]["course_inventory"]
    if not 0 <= index < len(doc["rows"]):
        raise HTTPException(404, "实验条目不存在")
    if any(f.path not in doc["notebooks"] for f in payload.findings):
        raise HTTPException(422, "引用不在本轮目录")
    row = doc["rows"][index]
    result = payload.model_dump()
    if row.get("result") and row["result"] != result:
        raise HTTPException(409, "此项已保存")
    doc = {**doc, "rows":[{**r, "result":result} if i == index else r for i,r in enumerate(doc["rows"])]}
    msg.citations = [{"course_inventory":doc}]
    db.commit()
    return {"saved":True}
