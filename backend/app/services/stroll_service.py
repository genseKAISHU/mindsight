"""随机漫步: 向量近邻 + 标签图游走 + MMR 多样化的线索流。

每一步在候选池中选卡:
    score = 语义相似度(若可用) * 0.55
          + 与上一步的标签重叠 * 0.45
          - 与已选集合的最大相似度 * λ(冗余惩罚)
无向量库时退化为纯标签图游走(依然可用,答辩演示不依赖模型)。
"""

import logging
import random

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Card

logger = logging.getLogger(__name__)

LAMBDA = 0.6  # MMR 冗余惩罚系数


def _card_text(card: Card) -> str:
    tags = "、".join(t.name for t in card.tags)
    return f"{card.content}\n标签:{tags}"


def _vector_neighbors(text: str, k: int) -> dict[int, float]:
    """向量近邻: {card_id: similarity 0..1}; 不可用时返回空。"""
    try:
        from app.services import rag_service

        hits = rag_service.retrieve(text, k=k)
        return {h["card_id"]: max(0.0, min(1.0, h["score"])) for h in hits}
    except Exception as e:  # noqa: BLE001 向量库缺席/LLM 失败都不致命
        logger.debug("向量近邻不可用,退化标签游走: %s", e)
        return {}


def trail(db: Session, count: int = 9) -> list[dict]:
    """生成一条线索流: [{card, reason, via_tag, score}]。"""
    total = db.scalar(select(Card.id).limit(1))
    if total is None:
        return []

    all_cards = list(db.scalars(select(Card).order_by(Card.created_at.desc()).limit(1000)).all())
    if len(all_cards) <= 1:
        start = all_cards[0]
        return [{"card": start, "reason": "start", "via_tag": None, "score": 1.0}]

    # 1) 起点: 偏好带标签的卡(线索更多)
    tagged = [c for c in all_cards if c.tags] or all_cards
    start = random.choice(tagged[-min(len(tagged), 200):] or tagged)
    chosen = [start]
    used_ids = {start.id}
    result = [{"card": start, "reason": "start", "via_tag": None, "score": 1.0}]

    # 起点的向量邻域(一次性取,给整条线索打底)
    vec_sims = _vector_neighbors(_card_text(start), k=max(24, count * 4))
    card_by_id = {c.id: c for c in all_cards}

    while len(result) < min(count, len(all_cards)):
        last = chosen[-1]
        last_tags = {t.name for t in last.tags}

        # 2) 候选: 与"已选卡片任一"共享标签 + 起点向量邻域
        candidates: dict[int, set[str]] = {}
        for c in chosen[-3:]:  # 只沿最近三步的标签扩散,保持线索连贯
            for t in c.tags:
                for c2 in all_cards:
                    if c2.id in used_ids:
                        continue
                    if t.name in {x.name for x in c2.tags}:
                        candidates.setdefault(c2.id, set()).add(t.name)
        for cid in vec_sims:
            if cid not in used_ids and cid in card_by_id:
                candidates.setdefault(cid, set())

        if not candidates:
            # 兜底: 随机补一张没选过的
            rest = [c for c in all_cards if c.id not in used_ids]
            if not rest:
                break
            pick = random.choice(rest)
            chosen.append(pick)
            used_ids.add(pick.id)
            result.append({"card": pick, "reason": "time", "via_tag": None, "score": 0.1})
            continue

        # 3) MMR 打分
        best, best_score, best_via, best_is_vec = None, -1.0, None, False
        for cid, via_tags in candidates.items():
            card2 = card_by_id[cid]
            vec_sim = vec_sims.get(cid, 0.0)
            tag_overlap = len(via_tags & last_tags) if via_tags & last_tags else (1 if via_tags else 0)

            # 与已选集合的冗余: 用共享标签数近似向量冗余(稳定且免费)
            redundancy = max(
                (len({t.name for t in card2.tags} & {x.name for x in c3.tags}) for c3 in chosen),
                default=0,
            )

            rel = vec_sim * 0.55 + min(tag_overlap, 3) * 0.18
            mmr = rel - redundancy * 0.12 * LAMBDA * 3
            # 新鲜感: 完全没标签交叠的候选略微降权
            if not via_tags & last_tags:
                mmr -= 0.08
            if mmr > best_score:
                best, best_score, best_via, best_is_vec = card2, mmr, via_tags & last_tags, vec_sim > 0

        if best is None:
            break
        chosen.append(best)
        used_ids.add(best.id)
        if best_via:
            reason = "tag"
            via = sorted(best_via)[0]
        elif best_is_vec:
            reason, via = "vector", None
        else:
            reason, via = "time", None
        result.append({"card": best, "reason": reason, "via_tag": via, "score": round(max(best_score, 0.0), 3)})

    return result
