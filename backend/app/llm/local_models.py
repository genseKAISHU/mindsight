"""只检查本机已有模型的元数据；不触发下载或推理。"""

from urllib.parse import urlsplit

import httpx

from app import config
from app.llm.base import LLMError


def local_url(base_url):
    url = (config.OLLAMA_BASE_URL if base_url is None else base_url).rstrip("/")
    addr = urlsplit(url)
    if addr.scheme not in {"http", "https"} or addr.hostname not in {"127.0.0.1", "::1", "localhost"} or addr.username:
        raise LLMError("本轮模型选择需要本机 Ollama 地址")
    return url


def _capabilities(client, name):
    info = client.post("/api/show", json={"model": name}).raise_for_status().json()
    caps = info.get("capabilities") or []
    reason = ""
    if info.get("remote_model") or info.get("remote_host") or name.endswith((":cloud", "-cloud")):
        reason = "云端模型"
    elif "completion" not in caps:
        reason = "仅向量化" if "embedding" in caps else "未声明对话能力"
    family = (info.get("details") or {}).get("family", "")
    thinking = "thinking" in caps
    descriptor = info.get("thinking")
    if isinstance(descriptor, dict):
        values = [v for v in (descriptor.get("values") or []) if type(v) is bool]
    else:
        # 当前本机 Qwen 的旧版元数据仅声明 thinking；其他旧模型只展示已知能力。
        values = [True, False] if thinking and family in {"qwen3", "qwen35"} else []
    hint = "" if len(values) == 2 else ("仅可选择已声明的思考选项" if thinking else "未声明思考能力")
    return dict(model=name, reason=reason, tools="tools" in caps, think_values=values, think_hint=hint)


def local_models(name=None, *, think=None, needs_tools=False, base_url=None):
    try:
        with httpx.Client(base_url=local_url(base_url), timeout=4, trust_env=False) as client:
            installed = client.get("/api/tags").raise_for_status().json()["models"]
            names = [row["name"] for row in installed]
            if name is not None:
                if name not in names:
                    raise LLMError("所选模型已不在本机，请刷新模型列表")
                item = _capabilities(client, name)
                if item["reason"]:
                    raise LLMError("无法使用这个对话模型：" + item["reason"])
                if think is not None and think not in item["think_values"]:
                    raise LLMError("所选模型不支持显式的思考开关")
                if needs_tools and not item["tools"]:
                    raise LLMError("所选模型未声明工具能力，请选择仅对话或更换模型")
                return item
            items = []
            for installed_name in names:
                try:
                    items.append(_capabilities(client, installed_name))
                except (httpx.HTTPError, ValueError, TypeError, AttributeError):
                    items.append(dict(model=installed_name, reason="能力读取失败", tools=False, think_values=[], think_hint="能力未知"))
            return items
    except (httpx.HTTPError, ValueError, TypeError, AttributeError, KeyError) as exc:
        raise LLMError("无法读取本机模型列表，请检查 Ollama 后刷新") from exc
