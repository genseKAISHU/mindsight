"""Ollama provider：默认本地模型服务（/api/chat 流式 + /api/embed 向量化）。"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator

import httpx

from app import config
from app.llm.base import LLMError, LLMProvider

# 超时设置：生成模型可能较慢（本地 CPU/GPU 推理），嵌入相对快
CHAT_TIMEOUT = 120.0
EMBED_TIMEOUT = 60.0


class OllamaProvider(LLMProvider):
    """直连 Ollama HTTP API 的 provider。

    base_url / model 每次调用时从 config 读取，方便测试与环境切换。
    """

    supports_tools: bool = True
    supports_tool_roundtrip: bool = True

    def _base_url(self) -> str:
        return config.OLLAMA_BASE_URL.rstrip("/")

    def _model(self) -> str:
        return os.getenv("OLLAMA_MODEL", config.OLLAMA_MODEL)

    def _embed_model(self) -> str:
        """向量化模型:独立配置,默认 bge-m3(生成模型不支持 embedding)。"""
        return os.getenv("OLLAMA_EMBED_MODEL", config.OLLAMA_EMBED_MODEL)

    # ---------- 对话 ----------

    def chat(self, messages: list[dict]) -> Iterator[str]:
        """流式对话：解析 NDJSON，每行取 message.content 并 yield。"""
        url = f"{self._base_url()}/api/chat"
        payload = {"model": self._model(), "messages": messages, "stream": True}
        try:
            with httpx.stream("POST", url, json=payload, timeout=CHAT_TIMEOUT) as resp:
                if resp.status_code != 200:
                    # 读取错误体给用户可读的提示
                    body = resp.read().decode("utf-8", errors="replace")[:300]
                    raise LLMError(f"Ollama 返回 {resp.status_code}: {body}")
                for line in resp.iter_lines():
                    if not line.strip():
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError as exc:
                        raise LLMError(f"Ollama 流式响应解析失败: {exc}") from exc
                    if "error" in chunk:
                        raise LLMError(f"Ollama 错误: {chunk['error']}")
                    piece = chunk.get("message", {}).get("content", "")
                    if piece:
                        yield piece
        except LLMError:
            raise
        except httpx.HTTPError as exc:
            raise LLMError(f"无法连接 Ollama 服务: {exc}") from exc

    def chat_complete(self, messages: list[dict]) -> str:
        """非流式对话：stream:false 一次拿全量回复。"""
        url = f"{self._base_url()}/api/chat"
        payload = {"model": self._model(), "messages": messages, "stream": False}
        try:
            resp = httpx.post(url, json=payload, timeout=CHAT_TIMEOUT)
        except httpx.HTTPError as exc:
            raise LLMError(f"无法连接 Ollama 服务: {exc}") from exc
        if resp.status_code != 200:
            raise LLMError(f"Ollama 返回 {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        if "error" in data:
            raise LLMError(f"Ollama 错误: {data['error']}")
        return data.get("message", {}).get("content", "")

    def chat_raw(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        """带工具的非流式对话(Ollama /api/chat stream:false)。

        返回原始 message dict:{"role","content","tool_calls"?};异常统一 LLMError。
        """
        url = f"{self._base_url()}/api/chat"
        payload: dict = {"model": self._model(), "messages": messages, "stream": False}
        if tools:
            payload["tools"] = tools
        try:
            resp = httpx.post(url, json=payload, timeout=CHAT_TIMEOUT)
        except httpx.HTTPError as exc:
            raise LLMError(f"无法连接 Ollama 服务: {exc}") from exc
        if resp.status_code != 200:
            raise LLMError(f"Ollama 返回 {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        if "error" in data:
            raise LLMError(f"Ollama 错误: {data['error']}")
        message = data.get("message") or {}
        if not isinstance(message, dict):
            raise LLMError("Ollama 返回的 message 结构异常")
        return message

    # ---------- 向量化 ----------

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """批量向量化：POST /api/embed，payload {model, input: [texts]}。"""
        if not texts:
            return []
        url = f"{self._base_url()}/api/embed"
        payload = {"model": self._embed_model(), "input": list(texts)}
        try:
            resp = httpx.post(url, json=payload, timeout=EMBED_TIMEOUT)
        except httpx.HTTPError as exc:
            raise LLMError(f"无法连接 Ollama 服务: {exc}") from exc
        if resp.status_code != 200:
            raise LLMError(f"Ollama 向量化失败({resp.status_code}): {resp.text[:300]}")
        data = resp.json()
        if "error" in data:
            raise LLMError(f"Ollama 向量化错误: {data['error']}")
        embeddings = data.get("embeddings")
        if not embeddings or len(embeddings) != len(texts):
            raise LLMError("Ollama 向量化返回数量与输入不一致")
        return embeddings
