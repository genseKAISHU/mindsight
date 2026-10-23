"""LLM 抽象基类与统一异常。

业务代码只允许通过 `app.llm.get_llm()` / `app.llm.embed_texts()` 访问模型能力，
禁止直接 import 任何具体 provider 或 SDK（见 docs/ARCHITECTURE.md「LLM 抽象层」）。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator


class LLMError(Exception):
    """LLM 服务统一异常：连接失败、超时、响应格式异常等都转成它。"""


class LLMProvider(ABC):
    """所有 provider 必须实现的统一接口。"""

    @abstractmethod
    def chat(self, messages: list[dict]) -> Iterator[str]:
        """流式对话：逐段 yield 助手回复的文本片段。

        messages 形如 [{"role": "system"|"user"|"assistant", "content": "..."}]。
        """

    @abstractmethod
    def chat_complete(self, messages: list[dict]) -> str:
        """非流式对话：一次性返回完整回复文本（内部拼接流式或走 stream:false）。"""

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """向量化一批文本，返回与输入等长的向量列表（各 provider 自行实现，可选）。"""
        raise LLMError(f"{type(self).__name__} 不支持向量化")
