"""卡片全文搜索：基于 MySQL FULLTEXT(ngram) 的 BOOLEAN MODE 检索。

为什么不走普通 LIKE：M2 要求按相关性排序，LIKE 无法给出分数；
MySQL 的 MATCH ... AGAINST 天然带相关性打分，配合 ngram 解析器支持中文。
"""

import sqlalchemy as sa
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Card, Tag, card_tag

# BOOLEAN MODE 的操作符字符（+ - @ > < ( ) ~ * "）进入查询前必须剔除，
# 否则轻则语义被篡改（+变 AND），重则 SQL 语法报错
_BOOLEAN_MODE_SPECIALS = set('+-@><()~*"')


def _sanitize_query(q: str) -> str:
    """清洗用户输入：剔除 BOOLEAN MODE 操作符字符，再按空白切分重新拼接。

    清洗后的多个词以空格连接，BOOLEAN MODE 下空格即隐式 OR。
    全是操作符 / 空白的输入清洗后为空串，由调用方按"无关键词"处理。
    """
    cleaned = "".join(ch for ch in q if ch not in _BOOLEAN_MODE_SPECIALS)
    return " ".join(word for word in cleaned.split() if word)


def search_cards(
    db: Session,
    q: str,
    tag: str | None,
    page: int,
    page_size: int,
) -> tuple[list[Card], int]:
    """全文检索卡片正文，返回 (items, total)。

    - q 为空或清洗后为空：直接返回空结果，不打数据库；
    - tag 非空：JOIN card_tag / tag，按标签名精确匹配过滤；
    - 相关性分数用字面 SQL 列 ``MATCH(card.content) AGAINST(:q IN BOOLEAN MODE) AS score``
      计算（func.match 无法表达 MATCH，只能用 sa.text），排序 score DESC、created_at DESC。
    """
    keywords = _sanitize_query((q or "").strip())
    if not keywords:
        return [], 0

    # 同一段 MATCH 文本分别用于 SELECT 列（打分）与 WHERE（命中过滤），参数 :q 复用
    score_col = sa.text("MATCH(card.content) AGAINST(:q IN BOOLEAN MODE) AS score")
    match_where = sa.text("MATCH(card.content) AGAINST(:q IN BOOLEAN MODE)")
    params = {"q": keywords}

    count_stmt = select(func.count(Card.id)).where(match_where)
    list_stmt = (
        select(Card, score_col)
        .where(match_where)
        # score 是 SELECT 别名；id 作最终并列排序键，保证同秒创建的卡片顺序稳定
        .order_by(sa.text("score DESC"), Card.created_at.desc(), Card.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    if tag:
        # tag.name 有唯一约束，联表不会产生重复行
        count_stmt = (
            count_stmt.join(card_tag, card_tag.c.card_id == Card.id)
            .join(Tag, Tag.id == card_tag.c.tag_id)
            .where(Tag.name == tag)
        )
        list_stmt = (
            list_stmt.join(card_tag, card_tag.c.card_id == Card.id)
            .join(Tag, Tag.id == card_tag.c.tag_id)
            .where(Tag.name == tag)
        )

    total = db.scalar(count_stmt, params=params) or 0
    cards = [row[0] for row in db.execute(list_stmt, params=params)]
    return cards, total
