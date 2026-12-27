"""从历史课程实验快照审阅、预览并原子写入课程档案。"""
import json
from hashlib import sha256
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Message
from app.models.portfolio import Portfolio

router = APIRouter(prefix="/api/course-inventories/{cid}/{mid}")
Role = Literal["提交版", "参考版", "记不清"]


class RowReview(BaseModel):
    reviewed: bool = False
    included: bool = False
    evidence: list[str] = Field(default_factory=list, max_length=3)
    versions: dict[str, Role] = Field(default_factory=dict, max_length=30)
    contribution: str = Field(default="", max_length=1500)


class Changes(BaseModel):
    revision: int = Field(ge=0)
    rows: dict[int, RowReview] = Field(max_length=200)


class Destination(BaseModel):
    revision: int = Field(ge=0)
    portfolio_id: int | None = Field(default=None, gt=0)
    title: str = Field(default="", max_length=200)
    request_id: UUID
    preview_id: str = Field(min_length=64, max_length=64)


def load(db, cid, mid, revision):
    msg = db.get(Message, mid, with_for_update=True)
    if not msg or msg.conversation_id != cid or msg.role != "assistant" or not msg.citations:
        raise HTTPException(404, "找不到课程清单")
    doc = msg.citations[0].get("course_inventory")
    if not doc:
        raise HTTPException(404, "找不到课程清单")
    if doc.get("review_revision", 0) != revision:
        raise HTTPException(409, "清单核对内容已更新，请刷新后重看")
    return msg, doc


def store(msg, doc, **updates):
    msg.citations = [{"course_inventory": {**doc, **updates}}, *msg.citations[1:]]


@router.put("/review")
def save(cid: int, mid: int, changes: Changes, db: Session = Depends(get_db)):
    msg, doc = load(db, cid, mid, changes.revision)
    for i, row in changes.rows.items():
        if not 0 <= i < len(doc["rows"]):
            raise HTTPException(422, "无效实验编号")
        result = doc["rows"][i].get("result") or {}
        paths = {f["path"] for f in result.get("findings", [])}
        if not set(row.evidence) <= paths or not set(row.versions) <= set(doc["notebooks"]):
            raise HTTPException(422, "版本或摘录不在历史快照中")
    revision = changes.revision + 1
    store(msg, doc, review_revision=revision, reviews={str(i):r.model_dump() for i,r in changes.rows.items()})
    db.commit()
    return {"revision":revision}


def notes(doc, cid, mid):
    entries = []
    for i, row in enumerate(doc["rows"]):
        edit = doc.get("reviews", {}).get(str(i), {})
        if not edit.get("included"):
            continue
        result = row.get("result") or {}
        versions = edit.get("versions", {})
        parts = ["报告：" + "、".join(row["reports"]), result.get("report_note") or "报告尚未核对。"]
        if result.get("screenshot"):
            parts.append("报告提及截图，未读取图中结果。")
        if "提交版" not in versions.values():
            parts.append("提交版本待确认。")
        for path, role in versions.items():
            parts.append(f"本人核对版本：{path} · {role}")
            if not any(f["path"] == path for f in result.get("findings", [])):
                parts.append("当时未读取此文件的结果。")
        for f in result.get("findings", []):
            if f["path"] in edit["evidence"]:
                parts.extend(["报告对应文件" if f["matched"] else "待归属候选", f["reason"], f["excerpt"]])
        if edit.get("contribution", "").strip():
            parts.append("本人补充分工：" + edit["contribution"].strip())
        parts.append(f"[查看会话 {cid} 的原始清单](/chat?conversation={cid})")
        content = "\n\n".join(parts)
        if len(content) > 100000:
            raise HTTPException(422, "笔记过长，请减少选用的摘录")
        entries.append(dict(id=str(uuid5(NAMESPACE_URL,f"mindsight:course/{cid}/{mid}/{i}")),kind="note",
                            title=("实验 "+row["number"]+" · "+row["title"])[:200],location="",content=content))
    if not entries:
        raise HTTPException(422, "请先勾选要入档的实验")
    return entries


def preview_id(entries):
    return sha256(json.dumps(entries, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


@router.get("/review/preview")
def preview(cid: int, mid: int, revision: int, db: Session = Depends(get_db)):
    _, doc = load(db, cid, mid, revision)
    entries = notes(doc, cid, mid)
    return {"entries":entries, "preview_id":preview_id(entries)}


@router.post("/review/archive")
def archive(cid: int, mid: int, target: Destination, db: Session = Depends(get_db)):
    msg, doc = load(db, cid, mid, target.revision)
    planned = notes(doc, cid, mid)
    if preview_id(planned) != target.preview_id:
        raise HTTPException(409, "来源已变动，请重新预览")
    created = doc.get("created_courses", {})
    key = str(target.request_id)
    pid = target.portfolio_id or created.get(key)
    if pid:
        course = db.get(Portfolio, pid, with_for_update=True)
        if not course or "course" not in course.categories:
            raise HTTPException(409, "目标课程档案不存在或分类已改变")
    else:
        if not target.title.strip():
            raise HTTPException(422, "请填写课程名称")
        course = Portfolio(title=target.title.strip(),categories=["course"],overview="",entries=[],draft="",candidates=[])
        db.add(course)
        db.flush()
        store(msg, doc, created_courses={**created,key:course.id})
    existing = {e["id"]:e for e in course.entries}
    removed = {r["entry"]["id"] for r in course.removed_entries or []}
    additions = []
    for item in planned:
        if item["id"] in removed:
            raise HTTPException(409, item["title"]+" 已移除，请到课程档案恢复")
        old = existing.get(item["id"])
        if old is not None and old != item:
            field = next((k for k in ("title", "content", "location", "kind") if old.get(k) != item.get(k)), None)
            detail = ""
            if field:
                previous, proposed = str(old.get(field, "")).splitlines(), str(item[field]).splitlines()
                i = next((n for n in range(min(len(previous), len(proposed))) if previous[n] != proposed[n]),
                         min(len(previous), len(proposed)))
                detail = " 档案中：" + (" ".join(previous[i:i+2]).strip()[:150] or "（结束）")
                detail += "；本次预览：" + (" ".join(proposed[i:i+2]).strip()[:150] or "（结束）")
            raise HTTPException(409, item["title"]+" 已有不同内容，原笔记保留。"+detail)
        if old is None:
            additions.append(item)
    if additions:
        course.entries = [*course.entries, *additions]
        course.revision += 1
    db.commit()
    return {"portfolio_id":course.id, "added":len(additions)}
