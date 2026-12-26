"""LLM 抽象基类与统一异常。

业务代码只允许通过 `app.llm.get_llm()` / `app.llm.embed_texts()` 访问模型能力，
禁止直接 import 任何具体 provider 或 SDK（见 docs/ARCHITECTURE.md「LLM 抽象层」）。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator


class LLMError(Exception):
    """LLM 服务统一异常：连接失败、超时、响应格式异常等都转成它。"""

    def __init__(self, message: str, *, code: str = "model_error"):
        super().__init__(message)
        self.code = code


class LLMProvider(ABC):
    """所有 provider 必须实现的统一接口。"""

    #: 是否支持工具调用(M6 Agent 探测用;子类按能力覆写)
    supports_tools: bool = False
    supports_tool_roundtrip: bool = False  # 普通卡片工具循环所需的工具结果消息

    @abstractmethod
    def chat(self, messages: list[dict]) -> Iterator[str]:
        """流式对话：逐段 yield 助手回复的文本片段。

        messages 形如 [{"role": "system"|"user"|"assistant", "content": "..."}]。
        """

    @abstractmethod
    def chat_complete(self, messages: list[dict]) -> str:
        """非流式对话：一次性返回完整回复文本（内部拼接流式或走 stream:false）。"""

    def chat_structured(self, messages: list[dict], schema: dict, limit: int) -> str:
        """提供结构化输出约束；通用实现仍由调用方验证正文。"""
        return self.chat_brief(messages, limit)

    def chat_brief(self, messages: list[dict], limit: int) -> str:
        """限长直接回答；没有专用参数的本机模拟使用普通回答。"""
        return self.chat_complete(messages)

    def chat_raw(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        """带工具的非流式对话：返回 provider 原始 message dict(可能含 tool_calls)。

        默认不支持工具调用(M6 Agent 会探测并降级为纯文本)。
        """
        raise LLMError(f"{type(self).__name__} 不支持工具调用")

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """向量化一批文本，返回与输入等长的向量列表（各 provider 自行实现，可选）。"""
        raise LLMError(f"{type(self).__name__} 不支持向量化")
