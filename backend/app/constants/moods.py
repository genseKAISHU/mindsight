"""情绪色板常量: 与前端 constants/moods.js 保持一致。

score 用于情绪曲线: 正值向阳,负值向阴。
"""

# (情绪名, 分数) — 顺序即色板顺序
MOOD_PALETTE: dict[str, float] = {
    "开心": 2.0,
    "感动": 1.5,
    "平静": 1.0,
    "平淡": 0.0,
    "疲惫": -1.0,
    "焦虑": -1.5,
    "低落": -2.0,
    "愤怒": -2.5,
}

MOOD_NAMES = list(MOOD_PALETTE.keys())


def mood_score(mood: str | None) -> float | None:
    """取情绪分数; 未知情绪返回 None。"""
    if not mood:
        return None
    return MOOD_PALETTE.get(mood)
