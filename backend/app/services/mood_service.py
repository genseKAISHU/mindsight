"""情绪自动标注: 心情卡未手选情绪时,由 LLM 从色板中选择。

LLM 不可用时静默返回 None(允许手工修正),绝不阻塞录入。
"""

import json
import logging
import re

from app.constants.moods import MOOD_NAMES

logger = logging.getLogger(__name__)

# 让 4B 级本地模型也能稳定输出: 只要求回一个词
_PROMPT = (
    "你是情绪标注器。阅读下面的日记片段,从这些词里选最贴切的一个,只输出这个词本身,不要任何其他内容:\n"
    + "、".join(MOOD_NAMES)
    + "\n\n片段:"
)


def auto_tag_mood(content: str) -> str | None:
    """用 LLM 给内容打情绪标签; 失败或超时返回 None。"""
    text = (content or "").strip()
    if not text:
        return None
    try:
        # 惰性导入: llm 抽象层缺席(未集成)时直接放弃
        from app.llm import get_llm
        from app.llm.base import LLMError

        answer = get_llm().chat_complete(
            [
                {"role": "system", "content": "你只输出一个中文情绪词。"},
                {"role": "user", "content": _PROMPT + text[:600]},
            ]
        )
    except Exception as e:  # noqa: BLE001 任何失败都不阻塞主流程
        logger.debug("情绪自动标注跳过: %s", e)
        return None

    if not answer:
        return None
    # 从回答里找出第一个命中的色板词(容错: 模型可能输出「情绪:焦虑」之类)
    for name in MOOD_NAMES:
        if name in answer:
            return name
    # 完全不命中时,尝试取回答中的中文词再匹配一次
    words = re.findall(r"[\u4e00-\u9fa5]{1,3}", answer)
    for w in words:
        if w in MOOD_NAMES:
            return w
    return None


def normalize_mood(mood: str | None) -> str | None:
    """清洗用户输入的情绪词(截断 + 去空白)。"""
    if not mood:
        return None
    mood = mood.strip()
    return mood[:32] if mood else None
