"""用已保存回答和当轮引用建立来源锁定的简历草稿。"""
import re
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Conversation, Message
from app.models.portfolio import Portfolio

router = APIRouter(prefix="/api/conversations/{cid}/messages/{mid}/resume-selections")
PATTERN = re.compile(r"^可用于简历的表述（按本人确认范围）：(.+?) \[(\d+)\] 版本第 (\d+) 行，分工第 (\d+) 行，输出第 (\d+) 行。$", re.M)


class Selection(BaseModel):
    option: int = Field(ge=0)
    original: str = Field(min_length=1, max_length=8000)
    text: str = Field(min_length=1, max_length=3000)
    reviewed: Literal[True]

    model_config = ConfigDict(extra="forbid")


def options(db, cid, mid, lock=False):
    conversation = db.get(Conversation, cid)
    msg = db.get(Message, mid)
    if not conversation or not conversation.portfolio_id or not msg or msg.conversation_id != cid or msg.role != "assistant":
        raise HTTPException(404, "找不到来源回答")
    doc = db.get(Portfolio, conversation.portfolio_id, with_for_update=lock)
    if not doc:
        raise HTTPException(404, "来源档案不存在")
    choices = []
    for match in PATTERN.finditer(msg.content):
        quote, index, *numbers = match.groups()
        refs = msg.citations or []
        if not 1 <= int(index) <= len(refs):
            continue
        src = refs[int(index)-1]
        lines = dict((n,v) for n,sep,v in (line.partition("  ") for line in src.get("content","").splitlines()) if sep)
        if not all(n in lines for n in numbers):
            continue
        evidence = [dict(label=label,line=int(n),value=lines[n]) for label,n in zip(("提交版本","本人分工","保存的输出"),numbers)]
        choices.append(dict(quote=quote,source_id=src["source_id"],source_title=src["title"],evidence=evidence,
                            simulation="模拟" in (doc.title+quote+lines[numbers[1]])))
    return doc, choices


@router.get("")
def inspect(cid:int, mid:int, db:Session=Depends(get_db)):
    doc, choices = options(db,cid,mid)
    return {"portfolio_id":doc.id,"title":doc.title,"choices":choices}


@router.post("")
def save(cid:int, mid:int, selection:Selection, db:Session=Depends(get_db)):
    doc, choices = options(db,cid,mid,True)
    if selection.option >= len(choices):
        raise HTTPException(422, "选句不存在")
    choice = choices[selection.option]
    if not selection.original.strip() or selection.original not in choice["quote"] or not selection.text.strip():
        raise HTTPException(422, "请从该段回答选择原句并填写改写")
    key = f"{cid}/{mid}/{selection.option}"
    for i, candidate in enumerate(doc.candidates or []):
        origin = candidate.get("answer_origin") or {}
        if origin.get("key")==key:
            if candidate["text"] != selection.text.strip() or origin["original"] != selection.original:
                raise HTTPException(409, "这段回答已有其他改写，请在来源档案查看草稿")
            return {"portfolio_id":doc.id,"index":i,"created":False}
    evidence = choice["evidence"]
    candidate = dict(source_id=choice["source_id"],source_title=choice["source_title"],revision=doc.revision,
                     purpose="resume",text=selection.text.strip(),additional_sources=[],
                     excerpt="\n".join(f"{r['label']}（第 {r['line']} 行）：{r['value']}" for r in evidence),
                     answer_origin=dict(key=key,original=selection.original,simulation=choice["simulation"],evidence=evidence))
    doc.candidates = [*(doc.candidates or []),candidate]
    doc.revision += 1
    db.commit()
    return {"portfolio_id":doc.id,"index":len(doc.candidates)-1,"created":True}
