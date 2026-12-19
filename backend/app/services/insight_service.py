"""洞察引擎: 近期卡片 → 三视角 prompt → LLM 报告 → 落库。"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.constants.perspectives import PERSPECTIVES
from app.models import Card, InsightReport

logger = logging.getLogger(__name__)

# 近期窗口与材料上限: 视角分析用最近 21 天、至多 50 张
WINDOW_DAYS = 21
MAX_CARDS = 50


def _recent_cards(db: Session) -> list[Card]:
    lo = datetime.now() - timedelta(days=WINDOW_DAYS)
    return list(
        db.scalars(
            select(Card)
            .where(Card.created_at >= lo)
            .order_by(Card.created_at.desc())
            .limit(MAX_CARDS)
        ).all()
    )


def _material(cards: list[Card]) -> str:
    """把卡片编成带序号与情绪标注的材料文本。"""
    lines = []
    for i, c in enumerate(cards, 1):
        mood = f"[{c.mood}]" if c.mood else ""
        lines.append(f"{i}. {mood}{c.content}")
    return "\n".join(lines)


def run_insight(db: Session, perspective: str) -> InsightReport:
    """跑一次视角分析并保存报告; 材料不足或模型失败给中文可读错误。"""
    meta = PERSPECTIVES.get(perspective)
    if meta is None:
        raise HTTPException(status_code=422, detail="未知视角,可选: " + "、".join(PERSPECTIVES))

    cards = _recent_cards(db)
    if len(cards) < 5:
        raise HTTPException(status_code=400, detail="近三周卡片不足 5 张,请补充记录后再生成分析")

    try:
        from app.llm import get_llm
        from app.llm.base import LLMError

        answer = get_llm().chat_complete(
            [
                {"role": "system", "content": meta["system"]},
                {
                    "role": "user",
                    "content": f"以下是用户近 {WINDOW_DAYS} 天的笔记记录(倒序):\n\n{_material(cards)}\n\n"
                    "请按系统要求输出分析。",
                },
            ]
        )
    except LLMError as e:
        raise HTTPException(status_code=503, detail=f"模型服务不可用:{e}") from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=503, detail="生成失败,请稍后重试") from e

    if not answer or not answer.strip():
        raise HTTPException(status_code=502, detail="模型返回为空,请重试")

    report = InsightReport(
        perspective=perspective,
        title=f"{meta['name']} · {datetime.now().strftime('%m月%d日')}",
        content=answer.strip(),
        cards_used=json.dumps([c.id for c in cards]),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def list_reports(db: Session, limit: int = 20) -> list[InsightReport]:
    return list(
        db.scalars(
            select(InsightReport).order_by(InsightReport.created_at.desc()).limit(limit)
        ).all()
    )


def get_report(db: Session, report_id: int) -> InsightReport:
    report = db.get(InsightReport, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="报告不存在")
    return report
