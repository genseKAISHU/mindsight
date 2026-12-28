"""OpenAI 兼容 provider：/v1/chat/completions + /v1/embeddings。

以后接 DeepSeek / Qwen 云服务 / GLM 等任何 OpenAI 兼容网关，
只需在 .env 配 OPENAI_BASE_URL / OPENAI_API_KEY / OPENAI_MODEL。
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from urllib.parse import urlsplit, urlunsplit

import httpx

from app import config
from app.llm.telemetry import measure, reported
from app.llm.base import LLMError, LLMProvider

CHAT_TIMEOUT = 120.0
EMBED_TIMEOUT = 60.0


def _record_usage(step, response):
    usage = response.get("usage")
    if not isinstance(usage, dict):
        usage = {}
    reported(step, response.get("model"), usage.get("prompt_tokens"), usage.get("completion_tokens"))


class OpenAICompatProvider(LLMProvider):
    """OpenAI 兼容协议实现（SSE 流式解析 delta.content）。"""

    supports_tools = True
    supports_tool_roundtrip = True
    requires_tool_call_id = True

    @staticmethod
    def _wire_messages(messages):
        """把内部工具结果转换为 Chat Completions 消息。"""
        wire = []
        for message in messages:
            if message.get("role") == "tool":
                call_id = message.get("tool_call_id")
                if not isinstance(call_id, str) or not call_id:
                    raise LLMError("工具结果缺少调用编号，无法继续模型请求")
                wire.append({"role": "tool", "tool_call_id": call_id, "content": message["content"]})
            else:
                wire.append(message)
        return wire

    def __init__(self, *, base_url=None, api_key=None, model=None, timeout=CHAT_TIMEOUT):
        self.base_url = config.OPENAI_BASE_URL if base_url is None else base_url
        self.api_key = config.OPENAI_API_KEY if api_key is None else api_key
        self.model = config.OPENAI_MODEL if model is None else model
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise LLMError("OPENAI_API_KEY 未配置，无法使用 openai_compat provider")
        return {"Authorization": f"Bearer {self.api_key}"}

    def _base(self) -> str:
        if not self.base_url:
            raise LLMError("OPENAI_BASE_URL 未配置，无法使用 openai_compat provider")
        try:
            address = urlsplit(self.base_url)
            if address.scheme not in ("http", "https") or not address.hostname or address.fragment:
                raise ValueError
            if address.username or address.password:
                raise ValueError
            address.port
        except ValueError as exc:
            raise LLMError("模型接口地址无效，请填写完整的 HTTP 或 HTTPS 地址") from exc
        return address

    def _chat_url(self) -> str:
        address = self._base()
        return urlunsplit((address.scheme, address.netloc, address.path.rstrip("/") + "/chat/completions", address.query, ""))

    def _embed_url(self) -> str:
        address = self._base()
        return urlunsplit((address.scheme, address.netloc, address.path.rstrip("/") + "/embeddings", address.query, ""))

    # ---------- 对话 ----------

    def chat(self, messages: list[dict]) -> Iterator[str]:
        """流式对话：解析 SSE 行 `data: {...}`，yield choices[0].delta.content。"""
        payload = {"model": self.model, "messages": messages, "stream": True}
        url, headers = self._chat_url(), self._headers()
        with measure("model", self.model) as step:
            try:
                with httpx.stream(
                    "POST", url, json=payload,
                    headers=headers, timeout=self.timeout,
                ) as resp:
                    if resp.status_code != 200:
                        raise LLMError(f"模型服务返回 HTTP {resp.status_code}")
                    finished = False
                    for line in resp.iter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        data = line[len("data:"):].strip()
                        if data == "[DONE]":
                            finished = True
                            break
                        try:
                            chunk = json.loads(data)
                        except json.JSONDecodeError as exc:
                            raise LLMError(f"SSE 响应解析失败: {exc}") from exc
                        if not isinstance(chunk, dict):
                            raise LLMError("模型服务流式响应格式异常")
                        if chunk.get("error"):
                            raise LLMError("模型服务报告流式生成错误")
                        # delta.content 可能为 None（首帧 role、末帧 finish_reason）
                        _record_usage(step, chunk)
                        piece = (chunk.get("choices") or [{}])[0].get("delta", {}).get("content")
                        if piece:
                            yield piece
                    if not finished:
                        raise LLMError("模型服务流式响应提前结束")
            except LLMError:
                raise
            except (httpx.HTTPError, httpx.InvalidURL) as exc:
                raise LLMError(f"无法连接模型服务: {exc}") from exc

    def chat_complete(self, messages: list[dict]) -> str:
        content = self.chat_raw(messages).get("content")
        if not isinstance(content, str):
            raise LLMError("模型服务未返回文本")
        return content

    def chat_raw(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        """请求文本或档案工具选择。工具只由心知执行。"""
        payload = {"model": self.model, "messages": self._wire_messages(messages), "stream": False}
        if tools:
            payload["tools"] = tools
        url, headers = self._chat_url(), self._headers()
        with measure("model", self.model) as step:
            try:
                resp = httpx.post(url, json=payload, headers=headers, timeout=self.timeout)
            except httpx.TimeoutException as exc:
                raise LLMError("无法连接模型服务：响应超时", code="model_timeout") from exc
            except (httpx.HTTPError, httpx.InvalidURL) as exc:
                raise LLMError("无法连接模型服务") from exc
            if resp.status_code != 200:
                hint = "，请确认模型和网关支持 Chat Completions 工具调用" if tools and resp.status_code in (400, 422) else ""
                raise LLMError(f"模型服务返回 HTTP {resp.status_code}{hint}")
            try:
                data = resp.json()
                message = data["choices"][0]["message"]
                _record_usage(step, data)
                if not isinstance(message, dict):
                    raise TypeError
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise LLMError("模型服务响应格式异常") from exc
            return message

    # ---------- 向量化 ----------

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """批量向量化：POST /v1/embeddings，按 index 排序保证与输入对齐。"""
        if not texts:
            return []
        payload = {"model": self.model, "input": list(texts)}
        url, headers = self._embed_url(), self._headers()
        with measure("embedding", self.model) as step:
            try:
                resp = httpx.post(
                    url, json=payload,
                    headers=headers, timeout=min(EMBED_TIMEOUT, self.timeout),
                )
            except (httpx.HTTPError, httpx.InvalidURL) as exc:
                raise LLMError(f"无法连接模型服务: {exc}") from exc
            if resp.status_code != 200:
                raise LLMError(f"向量化失败（HTTP {resp.status_code}）")
            try:
                body = resp.json()
                data = body["data"]
                _record_usage(step, body)
                if not isinstance(data, list) or len(data) != len(texts):
                    raise ValueError
                return [item["embedding"] for item in sorted(data, key=lambda d: d.get("index", 0))]
            except (ValueError, KeyError, TypeError, AttributeError) as exc:
                raise LLMError("向量化响应格式或数量异常") from exc
