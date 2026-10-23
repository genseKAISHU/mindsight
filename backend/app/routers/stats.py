"""统计路由: 热力图 / 情绪曲线 / 总览。"""

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.services import stats_service

router = APIRouter(prefix="/api/stats", tags=["stats"])


def _parse_date(value: str) -> dt.date:
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise ValueError("日期格式应为 YYYY-MM-DD")  # noqa: B904


@router.get("/heatmap")
def heatmap(
    start: str = Query(default=None, description="起始日期 YYYY-MM-DD,默认 140 天前"),
    end: str = Query(default=None, description="结束日期 YYYY-MM-DD,默认今天"),
    db: Session = Depends(get_db),
):
    try:
        start_d = _parse_date(start) if start else dt.date.today() - dt.timedelta(days=139)
        end_d = _parse_date(end) if end else dt.date.today()
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    if start_d > end_d:
        start_d = end_d
    # 防御性上限: 最多一年,避免全表扫描
    if (end_d - start_d).days > 366:
        start_d = end_d - dt.timedelta(days=366)
    return {"items": stats_service.heatmap(db, start_d, end_d)}


@router.get("/mood")
def mood_curve(
    days: int = Query(default=30, ge=1, le=366),
    db: Session = Depends(get_db),
):
    return {"items": stats_service.mood_curve(db, days)}


@router.get("/summary")
def summary(db: Session = Depends(get_db)):
    return stats_service.summary(db)
