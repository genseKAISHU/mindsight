"""LLM 抽象层统一入口：get_llm() / embed_texts()。

业务代码只允许 from app.llm import get_llm, embed_texts（见 CLAUDE.md「LLM 接入规则」）。
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import RLock

from app import config
from app.llm.base import LLMError, LLMProvider
from app.llm.local_models import local_models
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

chat_config_lock = RLock()


@dataclass(frozen=True)
class ChatConfig:
    provider: str
    model: str
    base_url: str = field(default="", repr=False)
    api_key: str = field(default="", repr=False)
    selected: bool = False
    think: bool | None = None


_turn_model = ContextVar("turn_model", default=None)


def choice_config(choice):
    return ChatConfig("ollama", choice.model, config.OLLAMA_BASE_URL, selected=True, think=choice.think)


@contextmanager
def model_scope(cfg):
    token = _turn_model.set(cfg)
    try:
        yield
    finally:
        _turn_model.reset(token)


def background_call(fn):
    """后台工作继承所选模型，但不继承前台计量。"""
    cfg = _turn_model.get()
    def run(*args):
        with model_scope(cfg):
            fn(*args)
    return run


def read_chat_config() -> ChatConfig:
    """采集同一次经历问答使用的模型配置，设置更新只影响后续尝试。"""
    if chosen := _turn_model.get():
        return chosen
    with chat_config_lock:
        name = config.get_llm_provider()
        if name == "ollama":
            return ChatConfig(name, os.getenv("OLLAMA_MODEL", config.OLLAMA_MODEL), config.OLLAMA_BASE_URL)
        if name == "openai_compat":
            return ChatConfig(name, config.OPENAI_MODEL, config.OPENAI_BASE_URL, config.OPENAI_API_KEY)
        return ChatConfig(name, name)


def get_llm(*, openai_probe: dict | None = None, chat_config: ChatConfig | None = None) -> LLMProvider:
    """按 config.get_llm_provider() 惰性返回当前 provider 的单例。"""
    if openai_probe is not None:
        return OpenAICompatProvider(**openai_probe, timeout=15.0)
    chat_config = chat_config or _turn_model.get()
    if chat_config is not None:
        if chat_config.provider == "ollama":
            if chat_config.selected:
                item = local_models(chat_config.model, think=chat_config.think, base_url=chat_config.base_url)
                provider = OllamaProvider(base_url=chat_config.base_url, model=chat_config.model,
                                          think=chat_config.think, selected=True)
                provider.supports_tools = provider.supports_tool_roundtrip = item["tools"]
                return provider
            return OllamaProvider(base_url=chat_config.base_url, model=chat_config.model)
        if chat_config.provider == "openai_compat":
            return OpenAICompatProvider(base_url=chat_config.base_url, model=chat_config.model,
                                        api_key=chat_config.api_key)
        if chat_config.provider == "mock":
            return MockProvider()
        raise LLMError("未知的模型服务，请检查设置")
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
