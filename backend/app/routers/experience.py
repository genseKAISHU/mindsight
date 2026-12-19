"""大学生活归档 / 经验凝结路由。"""

from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.services import experience_service

router = APIRouter(prefix="/api/experience", tags=["experience"])


class CondenseRequest(BaseModel):
    """经验凝结请求：可按生活分类限定范围，默认看近 90 天。"""

    category: Literal["course", "competition", "project", "other"] | None = Field(
        default=None, description="限定分类；为空表示不限分类"
    )
    days: int = Field(default=90, ge=1, le=3650, description="回看天数")


@router.get("/archive")
def archive(db: Session = Depends(get_db)) -> dict:
    """归档总览：各生活分类的记录条数。"""
    items = experience_service.archive_stats(db)
    return {"items": items, "total": sum(item["count"] for item in items)}


@router.post("/condense")
def condense(payload: CondenseRequest, db: Session = Depends(get_db)) -> dict:
    """把一段时间内（可按分类）的记录凝结成经验条目。"""
    return experience_service.condense(db, payload.category, payload.days)


@router.get("/condense")
def condense_get(
    category: str | None = Query(default=None, description="course / competition / project / other"),
    days: int = Query(default=90, ge=1, le=3650),
    db: Session = Depends(get_db),
) -> dict:
    """同上的 GET 版，方便直接点链接演示。"""
    return experience_service.condense(db, category, days)
