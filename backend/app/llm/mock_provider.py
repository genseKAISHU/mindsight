"""Mock provider：固定回声 + 确定性哈希向量，供测试与无模型环境使用。"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Iterator

from app.llm.base import LLMProvider
from app.llm.telemetry import measure

# 哈希向量维度（64 维 = sha256 hexdigest 恰好 64 个字符）
EMBED_DIM = 64


def _last_user_content(messages: list[dict]) -> str:
    """取最后一条用户消息内容，拼进回声文本。"""
    for msg in reversed(messages):
        if msg.get("role") == "user":
            return str(msg.get("content", ""))
    return ""


class MockProvider(LLMProvider):
    """不依赖任何外部服务的假实现。

    - chat：逐字 yield 含 "MOCK" 字样的回声文本，验证流式链路；
    - embed_texts：sha256 确定性哈希生成 64 维归一化向量（同文本必得同向量）。
    """

    def _echo(self, messages: list[dict]) -> str:
        return f"MOCK 回声：{_last_user_content(messages)}"

    def chat(self, messages: list[dict]) -> Iterator[str]:
        """逐字 yield 回声文本，模拟流式输出。"""
        with measure("model", "mock"):
            yield from self._echo(messages)

    def chat_complete(self, messages: list[dict]) -> str:
        """返回完整回声文本。"""
        with measure("model", "mock"):
            return self._echo(messages)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """每个文本的 sha256 hexdigest（64 个十六进制字符）映射为 64 维非负单位向量。

        取值域 [0,1]（int(c,16)/15）保证不同文本的向量彼此靠近
        （余弦相似度高、L2 距离远小于 1.5），方便测试中的向量检索总能命中。
        """
        vectors: list[list[float]] = []
        for text in texts:
            hexed = hashlib.sha256(text.encode("utf-8")).hexdigest()
            vec = [int(c, 16) / 15.0 for c in hexed]
            norm = math.sqrt(sum(x * x for x in vec)) or 1.0
            vectors.append([x / norm for x in vec])
        return vectors
