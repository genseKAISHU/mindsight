"""经历档案的创建、带版本保存和基于指定来源的草稿。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.llm import LLMError, get_llm
from app.models.portfolio import Portfolio

router = APIRouter(prefix="/api/portfolios", tags=["经历档案"])
Category = Literal["course", "competition", "project", "research", "other"]


class Entry(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    id: UUID
    kind: Literal["note", "material"]
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=100000)
    location: str = Field(default="", max_length=2048)


class Candidate(BaseModel):
    text: str = Field(max_length=30000)
    purpose: Literal["resume", "review"]
    source_id: UUID
    source_title: str = Field(max_length=200)
    excerpt: str = Field(max_length=8000)
    revision: int = Field(ge=1)


class Document(BaseModel):
    candidates: list[Candidate] = Field(default_factory=list)
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)
    categories: list[Category] = Field(default_factory=list)
    overview: str = Field(default="", max_length=10000)
    entries: list[Entry] = Field(default_factory=list)
    draft: str = Field(default="", max_length=30000)

    @field_validator("entries")
    @classmethod
    def unique_ids(cls, entries):
        if len({entry.id for entry in entries}) != len(entries):
            raise ValueError("来源编号重复")
        return entries

    @field_validator("categories")
    @classmethod
    def unique_categories(cls, values):
        return list(dict.fromkeys(values))


class Save(Document):
    revision: int = Field(ge=1)


def find(db, portfolio_id):
    doc = db.get(Portfolio, portfolio_id)
    if doc is None:
        raise HTTPException(404, "经历不存在")
    return doc


@router.get("")
def list_documents(db: Session = Depends(get_db)):
    rows = db.execute(select(Portfolio.id, Portfolio.title, Portfolio.categories,
                             Portfolio.updated_at).order_by(Portfolio.updated_at.desc(), Portfolio.id.desc()))
    return [dict(row) for row in rows.mappings()]


@router.post("", status_code=201)
def create(payload: Document, db: Session = Depends(get_db)):
    doc = Portfolio(**payload.model_dump(mode="json"))
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


@router.get("/{portfolio_id}")
def detail(portfolio_id: int, db: Session = Depends(get_db)):
    return find(db, portfolio_id)


@router.put("/{portfolio_id}")
def save(portfolio_id: int, payload: Save, db: Session = Depends(get_db)):
    values = payload.model_dump(mode="json", exclude={"revision"})
    if "candidates" not in payload.model_fields_set:
        values.pop("candidates")
    result = db.execute(update(Portfolio).where(
        Portfolio.id == portfolio_id, Portfolio.revision == payload.revision
    ).values(**values, revision=payload.revision + 1))
    if not result.rowcount:
        find(db, portfolio_id)
        raise HTTPException(409, "档案已有新版本，请先保留本地修改再重新打开")
    db.commit()
    return find(db, portfolio_id)


class DraftRequest(BaseModel):
    source_id: UUID
    revision: int
    purpose: Literal["resume", "review"]


@router.post("/{portfolio_id}/draft")
def draft(portfolio_id: int, payload: DraftRequest, db: Session = Depends(get_db)):
    doc = find(db, portfolio_id)
    if doc.revision != payload.revision:
        raise HTTPException(409, "档案已更新，请重新打开后生成")
    source = next((e for e in doc.entries if e["id"] == str(payload.source_id)), None)
    if source is None:
        raise HTTPException(404, "找不到选中的来源")
    task = ("写一条简历候选表述。区分个人贡献与团队成绩。"
            if payload.purpose == "resume" else "按情境、做法、结果归纳一条可复用经验。")
    excerpt = source["content"][:8000]
    messages = [
        {"role": "system", "content": task + "仅使用所给原文，缺失的事实标为待补充。不要推测路径内的内容。"},
        {"role": "user", "content": source["title"] + "\n" + excerpt},
    ]
    db.commit()  # 生成期间归还数据库连接
    try:
        answer = get_llm().chat_complete(messages).strip()
    except LLMError as exc:
        raise HTTPException(503, "模型服务暂不可用，请重试或手动整理草稿") from exc
    if not answer:
        raise HTTPException(502, "模型返回了空草稿")
    return Candidate(text=answer, source_id=source["id"], source_title=source["title"],
                     excerpt=excerpt, revision=payload.revision, purpose=payload.purpose)

