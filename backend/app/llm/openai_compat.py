"""OpenAI 兼容 provider：/v1/chat/completions + /v1/embeddings。

以后接 DeepSeek / Qwen 云服务 / GLM 等任何 OpenAI 兼容网关，
只需在 .env 配 OPENAI_BASE_URL / OPENAI_API_KEY / OPENAI_MODEL。
"""

from __future__ import annotations

import json
from collections.abc import Iterator

import httpx

from app import config
from app.llm.base import LLMError, LLMProvider

CHAT_TIMEOUT = 120.0
EMBED_TIMEOUT = 60.0


class OpenAICompatProvider(LLMProvider):
    """OpenAI 兼容协议实现（SSE 流式解析 delta.content）。"""

    def _headers(self) -> dict[str, str]:
        if not config.OPENAI_API_KEY:
            raise LLMError("OPENAI_API_KEY 未配置，无法使用 openai_compat provider")
        return {"Authorization": f"Bearer {config.OPENAI_API_KEY}"}

    def _chat_url(self) -> str:
        if not config.OPENAI_BASE_URL:
            raise LLMError("OPENAI_BASE_URL 未配置，无法使用 openai_compat provider")
        return config.OPENAI_BASE_URL.rstrip("/") + "/chat/completions"

    def _embed_url(self) -> str:
        if not config.OPENAI_BASE_URL:
            raise LLMError("OPENAI_BASE_URL 未配置，无法使用 openai_compat provider")
        return config.OPENAI_BASE_URL.rstrip("/") + "/embeddings"

    # ---------- 对话 ----------

    def chat(self, messages: list[dict]) -> Iterator[str]:
        """流式对话：解析 SSE 行 `data: {...}`，yield choices[0].delta.content。"""
        payload = {"model": config.OPENAI_MODEL, "messages": messages, "stream": True}
        try:
            with httpx.stream(
                "POST", self._chat_url(), json=payload,
                headers=self._headers(), timeout=CHAT_TIMEOUT,
            ) as resp:
                if resp.status_code != 200:
                    body = resp.read().decode("utf-8", errors="replace")[:300]
                    raise LLMError(f"模型服务返回 {resp.status_code}: {body}")
                for line in resp.iter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[len("data:"):].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError as exc:
                        raise LLMError(f"SSE 响应解析失败: {exc}") from exc
                    if chunk.get("error"):
                        raise LLMError(f"模型服务错误: {chunk['error']}")
                    # delta.content 可能为 None（首帧 role、末帧 finish_reason）
                    piece = (chunk.get("choices") or [{}])[0].get("delta", {}).get("content")
                    if piece:
                        yield piece
        except LLMError:
            raise
        except httpx.HTTPError as exc:
            raise LLMError(f"无法连接模型服务: {exc}") from exc

    def chat_complete(self, messages: list[dict]) -> str:
        """非流式对话：stream:false，取 choices[0].message.content。"""
        payload = {"model": config.OPENAI_MODEL, "messages": messages, "stream": False}
        try:
            resp = httpx.post(
                self._chat_url(), json=payload,
                headers=self._headers(), timeout=CHAT_TIMEOUT,
            )
        except httpx.HTTPError as exc:
            raise LLMError(f"无法连接模型服务: {exc}") from exc
        if resp.status_code != 200:
            raise LLMError(f"模型服务返回 {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"模型服务响应格式异常: {data}") from exc

    # ---------- 向量化 ----------

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """批量向量化：POST /v1/embeddings，按 index 排序保证与输入对齐。"""
        if not texts:
            return []
        payload = {"model": config.OPENAI_MODEL, "input": list(texts)}
        try:
            resp = httpx.post(
                self._embed_url(), json=payload,
                headers=self._headers(), timeout=EMBED_TIMEOUT,
            )
        except httpx.HTTPError as exc:
            raise LLMError(f"无法连接模型服务: {exc}") from exc
        if resp.status_code != 200:
            raise LLMError(f"向量化失败({resp.status_code}): {resp.text[:300]}")
        data = resp.json().get("data")
        if not data or len(data) != len(texts):
            raise LLMError("向量化返回数量与输入不一致")
        return [item["embedding"] for item in sorted(data, key=lambda d: d.get("index", 0))]
