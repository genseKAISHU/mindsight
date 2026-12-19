"""洞察路由: 三视角定义 / 生成报告 / 报告列表与详情。"""

import json
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy.orm import Session

from app.constants.perspectives import PERSPECTIVES
from app.database import get_db
from app.services import insight_service

router = APIRouter(prefix="/api/insights", tags=["insights"])


class PerspectiveOut(BaseModel):
    key: str
    name: str
    icon: str
    desc: str


class InsightReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    perspective: str
    title: str
    content: str
    cards_used: list[int] | None = None
    created_at: datetime

    @field_validator("cards_used", mode="before")
    @classmethod
    def _parse_cards_used(cls, v):
        """库里存 JSON 字符串,输出前解析为数组。"""
        if isinstance(v, str):
            try:
                return json.loads(v)
            except ValueError:
                return None
        return v


class InsightRunIn(BaseModel):
    perspective: str


@router.get("/perspectives", response_model=list[PerspectiveOut])
def list_perspectives():
    """三视角定义(前端卡片展示用)。"""
    return [PerspectiveOut(key=k, **{f: v[f] for f in ("name", "icon", "desc")}) for k, v in PERSPECTIVES.items()]


@router.post("/run", response_model=InsightReportOut, status_code=201)
def run_insight(payload: InsightRunIn, db: Session = Depends(get_db)):
    """生成一次视角分析(本地模型,可能需要一分钟)。"""
    report = insight_service.run_insight(db, payload.perspective)
    return report


@router.get("/reports", response_model=list[InsightReportOut])
def list_reports(limit: int = Query(default=20, ge=1, le=100), db: Session = Depends(get_db)):
    return insight_service.list_reports(db, limit)


@router.get("/reports/{report_id}", response_model=InsightReportOut)
def get_report(report_id: int, db: Session = Depends(get_db)):
    return insight_service.get_report(db, report_id)
