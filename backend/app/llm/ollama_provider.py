"""Ollama provider：默认本地模型服务（/api/chat 流式 + /api/embed 向量化）。"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator

import httpx

from app import config
from app.llm.telemetry import measure, reported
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

    def __init__(self, *, base_url: str | None = None, model: str | None = None, think: bool | None = None,
                 selected=False):
        self.base_url = base_url
        self.model = model
        self.think = think
        self.selected = selected

    def _base_url(self) -> str:
        return (config.OLLAMA_BASE_URL if self.base_url is None else self.base_url).rstrip("/")

    def _model(self) -> str:
        return os.getenv("OLLAMA_MODEL", config.OLLAMA_MODEL) if self.model is None else self.model

    def _embed_model(self) -> str:
        """向量化模型:独立配置,默认 bge-m3(生成模型不支持 embedding)。"""
        return os.getenv("OLLAMA_EMBED_MODEL", config.OLLAMA_EMBED_MODEL)

    # ---------- 对话 ----------

    def chat(self, messages: list[dict]) -> Iterator[str]:
        """流式对话：解析 NDJSON，每行取 message.content 并 yield。"""
        url = f"{self._base_url()}/api/chat"
        payload = {"model": self._model(), "messages": messages, "stream": True}
        if self.think is not None:
            payload["think"] = self.think
        with measure("model", payload["model"]) as step:
            step.update(requested_model=payload["model"], think=payload.get("think"))
            try:
                with httpx.stream("POST", url, json=payload, timeout=CHAT_TIMEOUT, trust_env=not self.selected) as resp:
                    if resp.status_code != 200:
                        # 读取错误体给用户可读的提示
                        body = resp.read().decode("utf-8", errors="replace")[:300]
                        raise LLMError(f"Ollama 返回 {resp.status_code}: {body}")
                    finished = False
                    has_thinking = False
                    for line in resp.iter_lines():
                        if not line.strip():
                            continue
                        try:
                            chunk = json.loads(line)
                        except json.JSONDecodeError as exc:
                            raise LLMError(f"Ollama 流式响应解析失败: {exc}") from exc
                        if "error" in chunk:
                            raise LLMError(f"Ollama 错误: {chunk['error']}")
                        has_thinking |= bool(chunk.get("message", {}).get("thinking"))
                        if chunk.get("done") is True:
                            finished = True
                            reported(step, chunk.get("model"), chunk.get("prompt_eval_count"), chunk.get("eval_count"))
                            step["reported_model"] = chunk.get("model")
                            step["thinking_output"] = has_thinking
                        piece = chunk.get("message", {}).get("content", "")
                        if piece:
                            yield piece
                    if not finished:
                        raise LLMError("Ollama 流式响应提前结束")
            except LLMError:
                raise
            except httpx.HTTPError as exc:
                raise LLMError(f"无法连接 Ollama 服务: {exc}") from exc

    def chat_complete(self, messages: list[dict]) -> str:
        """非流式对话：stream:false 一次拿全量回复。"""
        payload = {"model": self._model(), "messages": messages, "stream": False}
        message = self._post_chat(payload)
        content = message.get("content") or ""
        if not content.strip() and message.get("thinking") and not self.selected:
            # 推理模型偶尔耗尽预算而没有正文。只重试本地纯文本调用。
            content = self._post_chat({**payload, "think": False}).get("content") or ""
        return content

    def chat_structured(self, messages: list[dict], schema: dict, limit: int) -> str:
        result = self._post_chat({"model": self._model(), "messages": messages, "stream": False,
                                  "format": schema, "think": False, "options": {"num_predict": limit}})
        return result.get("content") or ""

    def chat_brief(self, messages: list[dict], limit: int) -> str:
        response = self._post_chat({"model": self._model(), "messages": messages, "stream": False,
                                    "think": False, "options": {"num_predict": limit}})
        return response.get("content") or ""

    def chat_raw(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        """带工具的非流式对话(Ollama /api/chat stream:false)。

        返回原始 message dict:{"role","content","tool_calls"?};异常统一 LLMError。
        """
        payload: dict = {"model": self._model(), "messages": messages, "stream": False}
        if tools:
            payload["tools"] = tools
        return self._post_chat(payload)

    def _post_chat(self, payload: dict) -> dict:
        url = f"{self._base_url()}/api/chat"
        if self.selected:
            payload.pop("think", None)
        if self.think is not None:
            payload["think"] = self.think
        with measure("model", payload["model"]) as step:
            step.update(requested_model=payload["model"], think=payload.get("think"))
            try:
                resp = httpx.post(url, json=payload, timeout=CHAT_TIMEOUT, **({"trust_env": False} if self.selected else {}))
            except httpx.TimeoutException as exc:
                raise LLMError(f"无法连接 Ollama 服务: {exc}", code="model_timeout") from exc
            except httpx.HTTPError as exc:
                raise LLMError(f"无法连接 Ollama 服务: {exc}") from exc
            if resp.status_code != 200:
                error_code = "model_error"
                if resp.status_code == 500 and "model runner has unexpectedly stopped" in resp.text[:300].casefold():
                    error_code = "model_runner_stopped"
                raise LLMError(f"Ollama 返回 {resp.status_code}: {resp.text[:300]}", code=error_code)
            data = resp.json()
            if "error" in data:
                raise LLMError(f"Ollama 错误: {data['error']}")
            reported(step, data.get("model"), data.get("prompt_eval_count"), data.get("eval_count"))
            step["reported_model"] = data.get("model")
            message = data.get("message") or {}
            if not isinstance(message, dict):
                raise LLMError("Ollama 返回的 message 结构异常")
            step["thinking_output"] = bool(message.get("thinking"))
            return message

    # ---------- 向量化 ----------

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """批量向量化：POST /api/embed，payload {model, input: [texts]}。"""
        if not texts:
            return []
        url = f"{self._base_url()}/api/embed"
        payload = {"model": self._embed_model(), "input": list(texts)}
        with measure("embedding", payload["model"]) as step:
            try:
                resp = httpx.post(url, json=payload, timeout=EMBED_TIMEOUT, **({"trust_env": False} if self.selected else {}))
            except httpx.HTTPError as exc:
                raise LLMError(f"无法连接 Ollama 服务: {exc}") from exc
            if resp.status_code != 200:
                raise LLMError(f"Ollama 向量化失败({resp.status_code}): {resp.text[:300]}")
            data = resp.json()
            if "error" in data:
                raise LLMError(f"Ollama 向量化错误: {data['error']}")
            reported(step, data.get("model"), data.get("prompt_eval_count"))
            embeddings = data.get("embeddings")
            if not embeddings or len(embeddings) != len(texts):
                raise LLMError("Ollama 向量化返回数量与输入不一致")
            return embeddings
