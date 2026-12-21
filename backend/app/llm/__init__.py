"""LLM 抽象层统一入口：get_llm() / embed_texts()。

业务代码只允许 from app.llm import get_llm, embed_texts（见 CLAUDE.md「LLM 接入规则」）。
"""

from __future__ import annotations

from app import config
from app.llm.base import LLMError, LLMProvider
from app.llm.mock_provider import MockProvider
from app.llm.ollama_provider import OllamaProvider
from app.llm.openai_compat import OpenAICompatProvider

# 按 provider 名称缓存实例：env 变了自然换实例，同一 provider 复用单例（惰性创建）
_instances: dict[str, LLMProvider] = {}

_PROVIDERS: dict[str, type[LLMProvider]] = {
    "ollama": OllamaProvider,
    "openai_compat": OpenAICompatProvider,
    "mock": MockProvider,
}


def get_llm(*, openai_probe: dict | None = None) -> LLMProvider:
    """按 config.get_llm_provider() 惰性返回当前 provider 的单例。"""
    if openai_probe is not None:
        return OpenAICompatProvider(**openai_probe, timeout=15.0)
    name = config.get_llm_provider()
    if name not in _PROVIDERS:
        raise LLMError(f"未知的 LLM_PROVIDER: {name}（可选: ollama / openai_compat / mock）")
    if name not in _instances:
        _instances[name] = _PROVIDERS[name]()
    return _instances[name]


def embed_texts(texts: list[str]) -> list[list[float]]:
    """向量化一批文本：按当前 provider 分发，任何异常统一转 LLMError。"""
    if not texts:
        return []
    try:
        vectors = get_llm().embed_texts(texts)
    except LLMError:
        raise
    except Exception as exc:  # noqa: BLE001 统一异常出口
        raise LLMError(f"向量化失败: {exc}") from exc
    if len(vectors) != len(texts):
        raise LLMError("向量化返回数量与输入不一致")
    return vectors


__all__ = ["get_llm", "embed_texts", "LLMError", "LLMProvider"]
