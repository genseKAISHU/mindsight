"""大学生活归档与经验凝结。

两层能力：
1) 归档：按"课程学习 / 竞赛比赛 / 项目实践 / 其他"统计记录分布，是"日常记录细化到大学生活"的入口；
2) 经验凝结：把某一分类（或近 N 天）的记录交给大模型，凝成可复用的经验条目（情境—做法—结果）。

LLM 调用一律走 app.llm 抽象层；模型不可用时退化为规则版摘要，保证离线也能演示。
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.constants.categories import (
    CATEGORY_KEYS,
    CATEGORY_LABELS,
    UNCLASSIFIED,
    UNCLASSIFIED_LABEL,
    label_of,
    normalize_category,
)
from app.llm import LLMError, get_llm
from app.models import Card

logger = logging.getLogger(__name__)

#: 一次凝结最多喂给模型多少张卡片（控制上下文与本地模型耗时）
MAX_CARDS_FOR_CONDENSE = 12
#: 单张卡片正文截断长度
CONTENT_CLIP = 300


def archive_stats(db: Session) -> list[dict]:
    """按生活分类统计记录条数（含未分类），始终返回固定顺序的 5 行。"""

    rows = db.execute(
        select(Card.category, func.count(Card.id)).group_by(Card.category)
    ).all()
    counted = {row[0] or UNCLASSIFIED: row[1] for row in rows}

    result = [
        {"category": key, "label": CATEGORY_LABELS[key], "count": counted.get(key, 0)}
        for key in CATEGORY_KEYS
    ]
    result.append(
        {"category": UNCLASSIFIED, "label": UNCLASSIFIED_LABEL, "count": counted.get(UNCLASSIFIED, 0)}
    )
    return result


def collect_cards(db: Session, category: str | None, days: int) -> list[Card]:
    """取出用于凝结的记录：近 days 天内、指定分类（为空则不限），按时间倒序。"""

    stmt = select(Card)
    key = normalize_category(category)
    if key:
        stmt = stmt.where(Card.category == key)
    since = datetime.now() - timedelta(days=days)
    stmt = stmt.where(Card.created_at >= since)
    stmt = stmt.order_by(Card.created_at.desc(), Card.id.desc()).limit(MAX_CARDS_FOR_CONDENSE)
    return list(db.scalars(stmt).all())


def _build_prompt(cards: list[Card], category_label: str, days: int) -> list[dict]:
    """拼提示词：要求模型只依据给定记录，输出可复用的经验条目。"""

    lines = []
    for idx, card in enumerate(cards, 1):
        content = card.content.strip().replace("\n", " ")[:CONTENT_CLIP]
        tags = "、".join(card.tag_names) or "无"
        lines.append(f"{idx}. [{card.created_at:%m-%d}] {content}（标签：{tags}）")
    joined = "\n".join(lines)

    system = (
        "你是大学生活档案助手。用户会给你一段时间的个人记录，"
        "请把它们凝结成可以在以后再用的经验，而不是复述记录。"
    )
    user = (
        f"以下是近 {days} 天关于「{category_label}」的记录：\n{joined}\n\n"
        "请输出 3-5 条经验条目，格式为：\n"
        "1) 情境：当时在做什么；\n"
        "   做法：我做了什么、为什么这么做；\n"
        "   结论：下次可以复用的做法或教训。\n"
        "只依据给出的记录，不要编造记录里没有的事实；记录不足以支撑经验时，直接说明。"
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _fallback_summary(cards: list[Card], category_label: str) -> str:
    """模型不可用时的规则版摘要：不编造，只把记录按标签归纳。"""

    tag_counter: dict[str, int] = {}
    for card in cards:
        for name in card.tag_names:
            tag_counter[name] = tag_counter.get(name, 0) + 1
    top_tags = sorted(tag_counter.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    tag_text = "、".join(f"{name}（{cnt}）" for name, cnt in top_tags) or "无标签"
    recent = "；".join(c.content.strip().replace("\n", " ")[:60] for c in cards[:3])
    return (
        f"（本地模型未启用，以下为归档摘要）「{category_label}」共取到 {len(cards)} 条记录，"
        f"高频标签：{tag_text}。最近记录：{recent}。"
        "启用本地模型后可在此基础上凝结为「情境—做法—结论」的经验条目。"
    )


def condense(db: Session, category: str | None, days: int = 90) -> dict:
    """把记录凝结成经验条目，返回结构化结果供前端直接展示。"""

    key = normalize_category(category)
    label = label_of(key)
    cards = collect_cards(db, key, days)

    if not cards:
        return {
            "category": key or "all",
            "label": label,
            "days": days,
            "card_count": 0,
            "summary": f"近 {days} 天没有可凝结的「{label}」记录，先多记几张再来。",
            "card_ids": [],
            "llm_used": False,
        }

    messages = _build_prompt(cards, label, days)
    used_llm = False
    try:
        summary = get_llm().chat_complete(messages).strip()
        used_llm = bool(summary)
    except LLMError as exc:
        logger.warning("经验凝结走规则兜底: %s", exc)
        summary = ""
    if not summary:
        summary = _fallback_summary(cards, label)

    return {
        "category": key or "all",
        "label": label,
        "days": days,
        "card_count": len(cards),
        "summary": summary,
        "card_ids": [card.id for card in cards],
        "llm_used": used_llm,
    }
