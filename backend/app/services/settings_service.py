"""M8 设置服务: LLM Provider 配置读写(.env 持久化 + 进程内热生效)、连通性测试、Markdown 导入导出。

铁律: 绝不碰 .env 里非 LLM 的键(DB_URL 等);写回保持原文件其他行原样。
"""

from __future__ import annotations

import os
import re
import time
from datetime import datetime
from pathlib import Path

import httpx
from dotenv import dotenv_values
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.models import Card

# 可被测试 monkeypatch 的 .env 路径
ENV_PATH: Path = config.BASE_DIR / ".env"

# 允许通过设置页读写的键(白名单,防止误写数据库连接等)
_WRITABLE_KEYS = {
    "LLM_PROVIDER",
    "OLLAMA_BASE_URL",
    "OLLAMA_MODEL",
    "OLLAMA_EMBED_MODEL",
    "OPENAI_BASE_URL",
    "OPENAI_API_KEY",
    "OPENAI_MODEL",
}

DEFAULTS = {
    "LLM_PROVIDER": "ollama",
    "OLLAMA_BASE_URL": "http://localhost:11434",
    "OLLAMA_MODEL": "my-qwen-test",
    "OLLAMA_EMBED_MODEL": "bge-m3",
    "OPENAI_BASE_URL": "",
    "OPENAI_API_KEY": "",
    "OPENAI_MODEL": "",
}


def read_settings() -> dict:
    """当前生效配置(以 .env 为准,缺省回填默认值;api_key 只回传是否已设置)。"""
    vals = {**DEFAULTS, **{k: v for k, v in dotenv_values(ENV_PATH).items() if v is not None}}
    return {
        "provider": vals["LLM_PROVIDER"],
        "ollama_base_url": vals["OLLAMA_BASE_URL"],
        "ollama_model": vals["OLLAMA_MODEL"],
        "ollama_embed_model": vals["OLLAMA_EMBED_MODEL"],
        "openai_base_url": vals["OPENAI_BASE_URL"],
        "openai_model": vals["OPENAI_MODEL"],
        "openai_api_key_set": bool(vals["OPENAI_API_KEY"]),
    }


def _rewrite_env(updates: dict[str, str]) -> None:
    """把 updates 中的键写回 .env;其他行原样保留,api_key 留空则删除该行。"""
    lines: list[str] = []
    seen: set[str] = set()
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=", line)
            key = m.group(1) if m else None
            if key in updates:
                seen.add(key)
                val = updates.pop(key)
                if val:  # 空值 → 删除该行
                    lines.append(f"{key}={val}")
                continue
            lines.append(line)
    for key, val in updates.items():  # 原文件没有的键追加到末尾
        if val:
            lines.append(f"{key}={val}")
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _live_apply(values: dict[str, str]) -> None:
    """让运行中的进程立刻用上新配置: 环境变量 + config 属性 + 清空 provider 缓存。"""
    from app.llm import _instances

    for k, v in values.items():
        os.environ[k] = v
        setattr(config, k, v)
    _instances.clear()


def update_settings(payload: dict) -> dict:
    """校验并保存 provider 配置(写 .env + 热生效),返回最新配置。"""
    provider = payload.get("provider", "ollama")
    if provider not in ("ollama", "openai_compat", "mock"):
        raise ValueError("provider 只能是 ollama / openai_compat / mock")

    updates = {
        "LLM_PROVIDER": provider,
        "OLLAMA_BASE_URL": (payload.get("ollama_base_url") or DEFAULTS["OLLAMA_BASE_URL"]).strip(),
        "OLLAMA_MODEL": (payload.get("ollama_model") or DEFAULTS["OLLAMA_MODEL"]).strip(),
        "OLLAMA_EMBED_MODEL": (payload.get("ollama_embed_model") or DEFAULTS["OLLAMA_EMBED_MODEL"]).strip(),
        "OPENAI_BASE_URL": (payload.get("openai_base_url") or "").strip(),
        "OPENAI_MODEL": (payload.get("openai_model") or "").strip(),
    }
    # api_key 传空字符串表示"不修改"
    api_key = payload.get("openai_api_key")
    if isinstance(api_key, str) and api_key.strip():
        updates["OPENAI_API_KEY"] = api_key.strip()

    unknown = set(updates) - _WRITABLE_KEYS
    if unknown:  # pragma: no cover 防御
        raise ValueError(f"不允许写入的键: {unknown}")

    _rewrite_env(dict(updates))
    _live_apply(updates if "OPENAI_API_KEY" in updates else updates)
    return read_settings()


def apply_temporarily(payload: dict):
    """临时应用一组配置(用于"先测后存"),返回恢复函数。"""
    snapshot = read_settings()
    updates = {
        "LLM_PROVIDER": payload.get("provider", snapshot["provider"]),
        "OLLAMA_BASE_URL": payload.get("ollama_base_url") or snapshot["ollama_base_url"],
        "OLLAMA_MODEL": payload.get("ollama_model") or snapshot["ollama_model"],
        "OLLAMA_EMBED_MODEL": payload.get("ollama_embed_model") or snapshot["ollama_embed_model"],
        "OPENAI_BASE_URL": payload.get("openai_base_url") or snapshot["openai_base_url"],
        "OPENAI_MODEL": payload.get("openai_model") or snapshot["openai_model"],
    }
    _live_apply(updates)

    def restore():
        _live_apply(
            {
                "LLM_PROVIDER": snapshot["provider"],
                "OLLAMA_BASE_URL": snapshot["ollama_base_url"],
                "OLLAMA_MODEL": snapshot["ollama_model"],
                "OLLAMA_EMBED_MODEL": snapshot["ollama_embed_model"],
                "OPENAI_BASE_URL": snapshot["openai_base_url"],
                "OPENAI_MODEL": snapshot["openai_model"],
            }
        )

    return restore


# ---------- 连通性测试 ----------

def test_connectivity(payload: dict | None = None) -> dict:
    """按(可选的临时)配置探测服务:可达性 / 模型列表 / 向量化 / 生成。

    返回 {ok, steps: [{name, ok, ms, detail}]}。任何一步失败不中断后续探测。
    """
    saved = read_settings()
    if (payload or {}).get("provider", saved["provider"]) == "openai_compat":
        return _test_compatible_model(payload or {}, saved)
    restore = apply_temporarily(payload) if payload else None
    steps: list[dict] = []
    try:
        cur = read_settings()
        base = cur["ollama_base_url"].rstrip("/")

        def probe(name: str, fn):
            t0 = time.perf_counter()
            try:
                detail = fn()
                steps.append({"name": name, "ok": True, "ms": round((time.perf_counter() - t0) * 1000), "detail": detail or ""})
            except Exception as e:  # noqa: BLE001 探测失败就是结果
                steps.append({"name": name, "ok": False, "ms": round((time.perf_counter() - t0) * 1000), "detail": str(e)[:160]})

        if cur["provider"] == "ollama":
            def _tags():
                r = httpx.get(f"{base}/api/tags", timeout=4)
                r.raise_for_status()
                names = [m.get("name", "?") for m in r.json().get("models", [])]
                return f"已安装模型: {', '.join(names) or '(无)'}"

            def _embed():
                from app.llm import embed_texts

                vec = embed_texts(["连通性测试"])
                return f"向量维度 {len(vec[0])}(模型 {cur['ollama_embed_model']})"

            def _chat():
                r = httpx.post(
                    f"{base}/api/chat",
                    json={"model": cur["ollama_model"], "messages": [{"role": "user", "content": "回复两个字:在线"}], "stream": False},
                    timeout=45,
                )
                r.raise_for_status()
                return f"生成模型 {cur['ollama_model']} 应答正常"

            probe("服务可达", _tags)
            probe("向量化", _embed)
            probe("生成", _chat)
        else:
            steps.append({"name": "mock 模式", "ok": True, "ms": 0, "detail": "无需连通外部服务"})

        return {"ok": all(s["ok"] for s in steps), "steps": steps}
    finally:
        restore and restore()


def _test_compatible_model(payload: dict, saved: dict) -> dict:
    """用独立配置和合成材料测试，避免临时切换正在服务的模型。"""
    from app.llm import LLMError, get_llm
    from app.services.portfolio_agent import choose_sources

    llm = get_llm(openai_probe={
        "base_url": (payload.get("openai_base_url") or saved["openai_base_url"]).strip(),
        "model": (payload.get("openai_model") or saved["openai_model"]).strip(),
        "api_key": (payload.get("openai_api_key") or config.OPENAI_API_KEY or "").strip(),
    })

    def generation():
        text = llm.chat_complete([{"role": "user", "content": "回复：在线"}]).strip()
        if not text:
            raise LLMError("模型返回空文本")
        return "模型生成了文本"

    def tools():
        numbers, _ = choose_sources(
            llm, [{"编号": 1, "标题": "测试资料", "摘要": "用于检查工具调用"}], "读取第 1 条测试资料", [],
        )
        if numbers != [1]:
            raise LLMError("模型未返回有效的 read_sources 调用")
        return "模型成功选择合成来源"

    def tool_roundtrip():
        schema = [{"type": "function", "function": {"name": "probe_value", "description": "读取测试值",
                   "parameters": {"type": "object", "properties": {}}}}]
        messages = [{"role": "user", "content": "请调用 probe_value，再复述返回的测试值。"}]
        message = llm.chat_raw(messages, tools=schema)
        calls = message.get("tool_calls")
        if not isinstance(calls, list) or len(calls) != 1 or not isinstance(calls[0], dict):
            raise LLMError("模型未返回可用的工具调用")
        call = calls[0]
        if (not isinstance(call.get("id"), str) or not call["id"]
                or not isinstance(call.get("function"), dict)
                or call["function"].get("name") != "probe_value"):
            raise LLMError("工具调用缺少编号或名称不正确")
        messages.append({"role": "assistant", "content": message.get("content") or "", "tool_calls": calls})
        messages.append({"role": "tool", "tool_call_id": call["id"], "content": '{"value":"mindsight-probe-42"}'})
        answer = llm.chat_complete(messages)
        if "mindsight-probe-42" not in answer:
            raise LLMError("模型未复述工具返回的测试值")
        return "模型读取并复述了合成工具结果"

    def streaming():
        pieces = list(llm.chat([{"role": "user", "content": "回复：在线"}]))
        if not "".join(pieces).strip():
            raise LLMError("模型流式返回空文本")
        return "模型流式生成了文本"

    def embedding():
        vectors = llm.embed_texts(["合成向量测试"])
        return f"向量维度 {len(vectors[0])}"

    steps = []
    checks = (("生成", generation), ("档案选材工具", tools), ("工具结果回传", tool_roundtrip),
              ("流式生成", streaming), ("卡片向量化（独立检查）", embedding))
    for name, check in checks:
        start = time.perf_counter()
        try:
            detail = check()
            ok = True
        except LLMError as exc:
            detail = str(exc)
            ok = False
        steps.append({"name": name, "ok": ok, "ms": round((time.perf_counter() - start) * 1000), "detail": detail})
    return {"ok": all(step["ok"] for step in steps[:4]), "steps": steps}


# ---------- Markdown 导入导出 ----------

def export_markdown(db: Session) -> str:
    """全部卡片导出为 Markdown(倒序,含类型/时间/情绪/标签头)。"""
    cards = list(db.scalars(select(Card).order_by(Card.created_at.desc(), Card.id.desc())).all())
    lines = [
        "# MindSight 心知 · 卡片导出",
        "",
        f"> 导出时间: {datetime.now().strftime('%Y-%m-%d %H:%M')} · 共 {len(cards)} 张",
        "",
    ]
    for c in cards:
        meta = [c.created_at.strftime("%Y-%m-%d %H:%M")]
        if c.mood:
            meta.append(f"情绪: {c.mood}")
        for t in c.tag_names:
            meta.append(f"#{t}")
        lines.append(f"### [{ '心情' if c.type == 'mood' else '知识' }] " + " | ".join(meta))
        lines.append("")
        lines.append(c.content)
        lines.append("")
        lines.append("---")
        lines.append("")
    return "\n".join(lines)


_HEADER = re.compile(r"^###\s*\[(心情|知识)\]\s*(.*)$")


def import_markdown(db: Session, content: str) -> dict:
    """解析导出格式的 Markdown 并建卡(时间戳取当前;类型/情绪/标签保留)。

    返回 {imported, skipped}。逐卡独立提交,坏片段跳过不中断。
    """
    from app.schemas.card import CardCreate
    from app.services import card_service

    imported = skipped = 0
    blocks = re.split(r"^###\s+\[", content, flags=re.MULTILINE)
    for block in blocks[1:]:
        try:
            head, _, body = block.partition("\n")
            hm = re.match(r"^(心情|知识)\]\s*(.*)$", head.strip())
            if not hm:
                skipped += 1
                continue
            type_ = "mood" if hm.group(1) == "心情" else "note"
            rest = hm.group(2)
            mood = None
            mm = re.search(r"情绪:\s*([^|#]+)", rest)
            if mm:
                mood = mm.group(1).strip() or None
            tags = [t.lstrip("#").strip() for t in re.findall(r"#([^\s|#]+)", rest)]
            text = body.strip().strip("-").strip()
            if not text:
                skipped += 1
                continue
            card_service.create_card(db, CardCreate(type=type_, content=text, mood=mood, tag_names=tags))
            imported += 1
        except Exception:  # noqa: BLE001 单卡失败不拖垮整批
            skipped += 1
    return {"imported": imported, "skipped": skipped}
