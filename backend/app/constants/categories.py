"""大学生活归档分类：把"日常记录"落到大学生活的具体维度。

课程学习 / 竞赛比赛 / 项目实践 / 其他 四类，用于归档页筛选与"经验凝结"的输入范围。
"""

from __future__ import annotations

CATEGORY_LABELS: dict[str, str] = {
    "course": "课程学习",
    "competition": "竞赛比赛",
    "project": "项目实践",
    "other": "其他",
}

UNCLASSIFIED = "unclassified"
UNCLASSIFIED_LABEL = "未分类"

CATEGORY_KEYS: tuple[str, ...] = tuple(CATEGORY_LABELS)


def normalize_category(value: str | None) -> str | None:
    """规整分类值：空串按未分类处理（None），非法值抛 ValueError。"""
    if value is None:
        return None
    key = str(value).strip().lower()
    if not key:
        return None
    if key not in CATEGORY_LABELS:
        allowed = " / ".join(CATEGORY_KEYS)
        raise ValueError(f"未知的生活归档分类: {value}（可选: {allowed}）")
    return key


def label_of(key: str | None) -> str:
    """分类 key → 中文名，供接口与前端展示。"""
    if not key:
        return UNCLASSIFIED_LABEL
    return CATEGORY_LABELS.get(key, key)
