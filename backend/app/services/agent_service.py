"""M6 Agent: 对话中可执行工具 + 会话滚动摘要记忆。

在 M3 RAG 检索的基础上,把"纯回答"升级为"能动手的助手":
  - create_card: 把对话里值得留下的内容写成卡片
  - search_cards: 全文检索用户自己的卡片
  - get_stats: 读总览数字
工具循环最多 TOOL_MAX_ROUNDS 轮,每轮的工具调用通过 SSE tool 帧实时下发;
会话超过 SUMMARY_THRESHOLD 条消息后,后台线程压缩出滚动摘要,注入后续 prompt。

provider 不支持工具(chat_raw 抛 LLMError)时自动降级为 M3 的纯流式回答。
"""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Iterator

from sqlalchemy import inspect, select

from app.database import SessionLocal
from app.llm import background_call, get_llm
from app.llm.base import LLMError
from app.llm.telemetry import measure
from app.services.run_trace import traced
from app.models import Card, Conversation, Message
from app.schemas.chat import stored_grants, calendar_enabled, stored_model_choice, stored_tool_mode
from uuid import uuid4
from app.services import calendar_mcp, stdio_registry, tool_evidence, line_window
from app.services import rag_service
from app.services.rag_service import _save_assistant_message, _sse_frame

logger = logging.getLogger(__name__)

TOOL_MAX_ROUNDS = 4
SUMMARY_THRESHOLD = 6  # 消息数超过即生成/刷新摘要

AGENT_SYSTEM = (
    "你是『心知』的私人笔记助手,可以调用工具来真正帮用户做事。规则:\n"
    "1) 用户让你记录/写下/存下什么时,调用 create_card(内容润色成完整的句子,type 按心情/知识判断);\n"
    "2) 用户问自己的记录时,优先依据下方注入的笔记片段回答;片段不够再用 search_cards 补充;\n"
    "3) 用户问数据/统计时调用 get_stats;\n"
    "4) 回答保持中文、简洁、克制;引用笔记片段时用 [1][2] 角标;\n"
    "5) 工具调用之后,把工具结果自然地讲给用户听,不要暴露原始 JSON。"
)

# Ollama 工具 schema
TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "create_card",
            "description": "为用户创建一张新卡片(把值得留下来的话存进笔记)",
            "parameters": {
                "type": "object",
                "properties": {
                    "type": {
                        "type": "string",
                        "enum": ["mood", "note"],
                        "description": "心情记录用 mood,知识/想法用 note",
                    },
                    "content": {"type": "string", "description": "卡片正文,完整的一句话或一段话"},
                    "tag_names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "标签列表,可为空",
                    },
                },
                "required": ["type", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_cards",
            "description": "全文检索用户已有的卡片,返回最相关的若干张",
            "parameters": {
                "type": "object",
                "properties": {"q": {"type": "string", "description": "检索关键词"}},
                "required": ["q"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_stats",
            "description": "读取用户的记录总览:卡片总数、标签数、连续记录天数、今日张数",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

_TOOL_SUMMARY = {
    "create_card": lambda r: f"已写入卡片 #{r.get('card_id')}",
    "search_cards": lambda r: f"检索到 {len(r.get('items', []))} 张卡片",
    "get_stats": lambda r: (
        f"共 {r.get('total_cards', 0)} 张卡片 · 连续 {r.get('streak_days', 0)} 天"
    ),
}


# ---------- 工具执行(每个工具独立短会话) ----------

def _tool_create_card(args: dict, *, conversation_id: int | None = None,
                      question_id: int | None = None, action_index: int = 0) -> dict:
    from app.schemas.card import CardCreate
    from app.services import card_service

    db = SessionLocal()
    try:
        if question_id is not None:
            inspector = inspect(db.get_bind())
            for table in ("conversation", "message", "card", "tag", "card_tag"):
                if inspector.get_table_options(table).get("mysql_engine", "").lower() != "innodb":
                    raise ValueError("当前数据库表不支持安全重试，请先迁移到 InnoDB")
            db.get(Conversation, conversation_id, with_for_update=True)
            question = db.get(Message, question_id)
            if question is None or question.conversation_id != conversation_id or question.role != "user":
                raise ValueError("找不到对应的用户请求")
            if stored_tool_mode(question) != "write":
                raise ValueError("本轮未授权写速记")
            actions = list(question.citations or [])
            prior = next((item for item in actions if item.get("action_index") == action_index), None)
            if prior:
                if prior.get("arguments") != args:
                    raise ValueError("重试时建卡内容发生变化，请核对之前创建的卡片")
                return {"card_id": prior["card_id"], "ok": True, "replayed": True}
            latest = db.scalar(select(Message.id).where(Message.conversation_id == conversation_id)
                               .order_by(Message.id.desc()).limit(1))
            if latest != question_id:
                raise ValueError("会话已更新，请重新发起请求")
        card = card_service.create_card(
            db,
            CardCreate(
                type=args.get("type", "note"),
                content=(args.get("content") or "").strip(),
                tag_names=args.get("tag_names") or [],
            ), commit=question_id is None,
        )
        if question_id is not None:
            actions.append({"action_index": action_index, "card_id": card.id, "arguments": args,
                            "event": {"name": "create_card", "summary": f"已写入卡片 #{card.id}"}})
            question.citations = actions
            db.commit()
            db.refresh(card)
            card_service._sync_vector_upsert(card)
        # 心情卡走后台异步情绪标注(与 API 创建路径行为一致)
        if card.type == "mood" and not card.mood:
            threading.Thread(
                target=background_call(card_service.auto_tag_card_async), args=(card.id,), daemon=True
            ).start()
        return {"card_id": card.id, "ok": True}
    finally:
        db.close()


def _tool_search_cards(args: dict) -> dict:
    from app.services import search_service

    db = SessionLocal()
    try:
        q = (args.get("q") or "").strip()
        cards, total = search_service.search_cards(db, q, tag=None, page=1, page_size=5)
        return {
            "total": total,
            "items": [
                {"card_id": c.id, "type": c.type, "mood": c.mood, "content": c.content[:200]}
                for c in cards
            ],
        }
    finally:
        db.close()


def _tool_get_stats(_: dict) -> dict:
    from app.services import stats_service

    db = SessionLocal()
    try:
        return stats_service.summary(db)
    finally:
        db.close()


_TOOL_IMPLS = {
    "create_card": _tool_create_card,
    "search_cards": _tool_search_cards,
    "get_stats": _tool_get_stats,
}


def _parse_tool_args(raw) -> dict:
    """兼容两种 arguments 形态: JSON 字符串(旧版 Ollama)或已是 dict(新版)。"""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except ValueError:
            return {}
    return {}


def execute_tool(name: str, args: dict) -> dict:
    """执行一个工具并返回结果 dict;未知工具返回错误说明。"""
    impl = _TOOL_IMPLS.get(name)
    if impl is None:
        return {"error": f"未知工具 {name}"}
    try:
        return impl(args or {})
    except Exception as e:  # noqa: BLE001 工具失败不拖垮整个回答
        logger.warning("工具 %s 执行失败: %s", name, e)
        return {"error": str(e)[:200]}


def _record_tool_event(conversation_id: int, question_id: int, event: dict) -> None:
    """把实际工具结果写入所属消息，以便断线和重开后核对。"""
    with SessionLocal() as db:
        db.get(Conversation, conversation_id, with_for_update=True)
        message = db.get(Message, question_id)
        if message is None or message.conversation_id != conversation_id or message.role != "user":
            raise LLMError("会话已更新，无法保存工具记录")
        message.citations = [*(message.citations or []), {"event": event}]
        db.commit()


# ---------- 会话摘要记忆 ----------

def summarize_conversation(conversation_id: int) -> None:
    """把会话压缩成滚动摘要(后台线程调用;失败静默)。"""
    db = SessionLocal()
    try:
        conversation = db.get(Conversation, conversation_id)
        if conversation is None:
            return
        messages = list(
            db.scalars(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.id)
            ).all()
        )
        if len(messages) < SUMMARY_THRESHOLD:
            return
        transcript = "\n".join(
            f"{'用户' if m.role == 'user' else '助手'}: {m.content[:160]}" for m in messages
        )
        try:
            summary = get_llm().chat_complete(
                [
                    {
                        "role": "system",
                        "content": "把下面的对话压缩成 120 字以内的中文摘要,保留用户关注的核心问题和已给出的关键结论。",
                    },
                    {"role": "user", "content": transcript},
                ]
            )
        except LLMError as e:
            logger.debug("会话摘要跳过: %s", e)
            return
        if summary and summary.strip():
            conversation.summary = summary.strip()[:600]
            db.commit()
    finally:
        db.close()


def _kick_summary_thread(conversation_id: int) -> None:
    threading.Thread(
        target=background_call(summarize_conversation), args=(conversation_id,), daemon=True
    ).start()


# ---------- Agent 主循环 ----------

def stream_agent_answer(conversation_id: int, *, question_id=None, attempt_id=None, local_stdio=False) -> Iterator[str]:
    """带工具的流式回答: RAG 检索 → 工具循环 → 逐段 delta → 摘要记忆。

    帧格式在 M3 基础上新增:
      {"type": "tool", "name": "...", "summary": "..."}  工具执行播报
    """
    # 阶段 1: 读待答问题/历史/摘要(短会话)
    db = SessionLocal()
    try:
        conversation = db.get(Conversation, conversation_id)
        if conversation is not None:
            messages = list(
                db.scalars(
                    select(Message)
                    .where(Message.conversation_id == conversation_id)
                    .order_by(Message.id)
                ).all()
            )
            summary = conversation.summary
        else:
            messages, summary = [], None
    finally:
        db.close()

    if conversation is None:
        yield _sse_frame({"type": "error", "detail": "会话不存在"})
        return
    from app.services.portfolio_attempts import materials_for, task_for
    scoped = bool(messages and messages[-1].role == "user" and materials_for(messages[-1]))
    if scoped:
        if question_id != messages[-1].id or not attempt_id:
            yield _sse_frame({"type": "state", "detail": "请查看这次材料提问的执行记录"})
            return
        from app.services.scoped_chat import stream_materials
        stream = stream_materials(conversation_id, question_id, attempt_id, messages[-1].content, task_for(messages[-1]))
        yield from traced(stream, conversation_id, question_id, attempt_id, choice=stored_model_choice(messages[-1]))
        return
    if conversation.portfolio_id is not None:
        from app.services.portfolio_agent import stream_portfolio_answer
        if (not messages or messages[-1].role != "user"
                or question_id is not None and question_id != messages[-1].id):
            yield _sse_frame({"type": "state", "detail": "请查看这条提问在会话中的记录"})
            return
        history = [{"role": m.role, "content": m.content} for m in messages[:-1]]
        stream = stream_portfolio_answer(conversation_id, conversation.portfolio_id, history,
                                        messages[-1].content, messages[-1].id, attempt_id)
        yield from traced(stream, conversation_id, messages[-1].id, attempt_id, choice=stored_model_choice(messages[-1]))
        return

    if not messages or messages[-1].role != "user":
        yield _sse_frame({"type": "error", "detail": "没有待回答的问题"})
        return

    if question_id is not None and question_id != messages[-1].id:
        yield _sse_frame({"type": "state", "detail": "会话已更新，请查看对应提问"})
        return
    if stored_grants(messages[-1]) and not local_stdio:
        yield _sse_frame({"type": "error", "detail": "请在本机页面运行所选 MCP 工具"})
        return
    yield from traced(_ordinary_answer(conversation_id, messages, summary), conversation_id, messages[-1].id,
                      choice=stored_model_choice(messages[-1]))


def _ordinary_answer(conversation_id, messages, summary):
    mode = stored_tool_mode(messages[-1]) or "read"
    allowed = {"chat": (), "read": ("search_cards", "get_stats"),
               "write": ("search_cards", "get_stats", "create_card")}[mode]
    question = messages[-1].content
    history = [{"role": m.role, "content": m.content} for m in messages[:-1]]

    # 阶段 2: RAG 检索(可能失败,失败则空命中继续——工具仍可用)
    try:
        llm = get_llm()
        if stored_model_choice(messages[-1]) and allowed and not llm.supports_tool_roundtrip:
            raise LLMError("所选模型的工具能力已变化，请新建一条提问")
    except LLMError as exc:
        yield _sse_frame({"type": "error", "detail": str(exc)})
        return
    try:
        hits = []
        if mode != "chat":
            with measure("tool", "retrieve") as step:
                hits = rag_service.retrieve(question)
                step["detail"] = f"检索到 {len(hits)} 条速记"
    except Exception:  # noqa: BLE001
        hits = []

    # 阶段 3: 组装 agent prompt(注入笔记片段 + 会话摘要)
    system = {
        "chat": "用中文直接回答。你只有本次对话的上下文，本轮没有查询记录或执行工具的权限。",
        "read": "用中文回答。本轮可以查询已有笔记和统计，不能写入速记。引用检索片段时标出[编号]。",
        "write": AGENT_SYSTEM,
    }[mode]
    if summary:
        system += f"\n\n此前对话摘要:\n{summary}"
    if hits:
        fragments = "\n".join(f"[{i}] {h['content']}" for i, h in enumerate(hits, 1))
        system += f"\n\n当前检索到的笔记片段:\n{fragments}"
    chat_messages: list[dict] = [{"role": "system", "content": system}]
    chat_messages += history[-rag_service.HISTORY_LIMIT:]
    chat_messages.append({"role": "user", "content": question})

    # 阶段 4: 工具循环(provider 不支持则降级纯流式)
    supports_tools = getattr(llm, "supports_tool_roundtrip", False)
    tools = [tool for tool in TOOLS_SCHEMA if tool["function"]["name"] in allowed]
    grants = {stdio_registry.alias(g): g for g in stored_grants(messages[-1])}
    window = line_window.requested_window(question)
    course_servers = set()
    searches = {}
    for name, grant in grants.items():
        try:
            row = stdio_registry.current(grant["server"], grant["version"])
            if stdio_registry.is_course_reader(row):
                course_servers.add(grant["server"])
            if grant["tool"] not in row["tools"] or not grant["tool"]["readonly"] or not supports_tools or mode == "chat":
                raise ValueError("工具或模型能力已变化，请重新选择")
        except ValueError as exc:
            yield _sse_frame({"type": "error", "detail": str(exc)})
            return
        tools.append({"type": "function", "function": {"name": name, "description": grant["tool"]["description"],
                                                       "parameters": grant["tool"]["schema"]}})
    allowed = (*allowed, *grants)
    if grants:
        chat_messages[0]["content"] += " 课程材料请实际调用本轮勾选的 MCP 工具核实。搜索只提供位置，没有读到的正文不能引用。"
    if calendar_enabled(messages[-1]):
        if not supports_tools:
            yield _sse_frame({"type": "error", "detail": "所选模型不支持 MCP 工具调用"})
            return
        try:
            tools.append(calendar_mcp.request())
        except Exception:
            yield _sse_frame({"type": "error", "detail": "本机日历 MCP 连接失败，请重试"})
            return
        allowed = (*allowed, calendar_mcp.NAME)
        chat_messages[0]["content"] += " 查询日期的星期和 ISO 周时请实际调用 calendar_lookup。"

    evidence_calls = {}
    uses_mcp = bool(grants or calendar_enabled(messages[-1]))
    if uses_mcp:
        chat_messages[0]["content"] += " 根据工具结果回答时，在相关句子后原样复制返回中对应的出处标记（含原文）。只写与结论相关的标记；位置命中不能证明源码内容。"
    if not supports_tools or not allowed:
        # 降级: M3 纯流式回答
        try:
            parts = []
            for piece in llm.chat(chat_messages):
                parts.append(piece)
                yield _sse_frame({"type": "delta", "text": piece})
            if not "".join(parts).strip():
                raise LLMError("模型返回空回答")
            message_id = _save_assistant_message(conversation_id, "".join(parts), hits, question_id=messages[-1].id)
            if message_id is None:
                yield _sse_frame({"type": "error", "detail": "会话已更新，请重新打开查看"})
                return
            yield _sse_frame({"type": "done", "citations": hits, "message_id": message_id})
        except LLMError as exc:
            yield _sse_frame({"type": "error", "detail": f"模型服务不可用:{exc}"})
        return

    try:
        answer = ""
        write_index = 0
        for _round in range(TOOL_MAX_ROUNDS):
            message = llm.chat_raw(chat_messages, tools=tools)
            tool_calls = message.get("tool_calls") or []
            if not tool_calls:
                answer = (message.get("content") or "").strip()
                break
            if not isinstance(tool_calls, list) or any(
                not isinstance(call, dict) or not isinstance(call.get("function"), dict)
                or not isinstance(call["function"].get("name"), str)
                or not call["function"]["name"]
                or (getattr(llm, "requires_tool_call_id", False)
                    and (not isinstance(call.get("id"), str) or not call["id"]))
                for call in tool_calls
            ):
                raise LLMError("模型返回的工具调用格式不完整")
            if getattr(llm, "requires_tool_call_id", False):
                ids = [call["id"] for call in tool_calls]
                if len(ids) != len(set(ids)):
                    raise LLMError("模型返回了重复的工具调用编号")
            # 记录 assistant 的工具调用回合
            chat_messages.append(
                {
                    "role": "assistant",
                    "content": message.get("content") or "",
                    "tool_calls": tool_calls,
                }
            )
            for call in tool_calls:
                fn = call.get("function", {})
                name = fn.get("name", "")
                args = _parse_tool_args(fn.get("arguments"))
                with measure("tool", name) as step:
                    if name not in allowed:
                        if name.startswith("mcp_"):
                            step["arguments"] = args
                        result = {"error": "本轮未授权此工具" if name in _TOOL_IMPLS or name == calendar_mcp.NAME or name.startswith("mcp_") else "未知工具"}
                    elif name in grants:
                        grant = grants[name]
                        step.update(service=grant["label"], tool=grant["tool"]["name"], arguments=args)
                        audit = None
                        server = grant["server"]
                        if window and server in course_servers and step["tool"] == "read_lines":
                            audit = line_window.check(window, question, searches.get(server, []), args)
                            step["window_check"] = audit
                            step["arguments"] = audit["executed"]
                        try:
                            if audit and audit["decision"] == "blocked":
                                raise ValueError(audit["reason"])
                            value, clipped = stdio_registry.invoke(grant, step["arguments"])
                            result = value if isinstance(value, dict) else {"output": value}
                            step["truncated"] = clipped or result.get("truncated") is True
                            if server in course_servers and step["tool"] == "search_text" and "error" not in result:
                                searches.setdefault(server, []).append({"arguments": args, "result": result})
                            if audit and result.get("end", audit["executed"]["end"]) < audit["executed"]["end"]:
                                audit["reason"] = "已到文件末尾，实际返回少于请求行数。"
                        except stdio_registry.ToolChanged as exc:
                            step["result"] = {"error": str(exc)}
                            step["detail"] = str(exc)
                            raise LLMError(str(exc)) from exc
                        except ValueError as exc:
                            result = {"error": str(exc)}
                        step["result"] = result
                    elif name == calendar_mcp.NAME:
                        if set(args) != {"iso_date"} or not isinstance(args["iso_date"], str) or len(args["iso_date"]) != 10:
                            result = {"error": "需要一个 YYYY-MM-DD 格式的 iso_date 参数"}
                        else:
                            step["arguments"] = args
                            try:
                                result = calendar_mcp.request(args)
                            except Exception:
                                result = {"error": "本机日历 MCP 请求未完成，请重试"}
                        step["result"] = result
                    elif name == "create_card":
                        try:
                            result = _tool_create_card(args, conversation_id=conversation_id,
                                                       question_id=messages[-1].id, action_index=write_index)
                        except Exception as exc:
                            result = {"error": str(exc)[:200]}
                        write_index += 1
                    else:
                        result = execute_tool(name, args)
                    summary_text = (f"工具 {name} 执行失败：{result['error']}" if "error" in result else
                                    _TOOL_SUMMARY.get(name, lambda r: f"调用了 {name}")(result))
                    if "error" in result:
                        denied = name not in allowed or step.get("window_check", {}).get("decision") == "blocked"
                        step["status"] = "blocked" if denied else "failed"
                    step["detail"] = summary_text
                    if "result" in step and "error" not in result:
                        eid = "E" + uuid4().hex[:12]
                        step["evidence_id"] = eid
                        evidence_calls[eid] = step
                if name != "create_card" or "error" in result:
                    _record_tool_event(conversation_id, messages[-1].id, {"name": name, "summary": summary_text})
                yield _sse_frame({"type": "tool", "name": name, "summary": summary_text, "measured": True})
                if step.get("window_check", {}).get("decision") == "blocked":
                    answer = step["window_check"]["reason"]
                    break
                tool_result = {"role": "tool", "tool_name": name, "name": name,
                               "content": json.dumps(result, ensure_ascii=False) if name in grants else json.dumps(result, ensure_ascii=False)[:1200]}
                if step.get("evidence_id"):
                    options = tool_evidence.reference_options(step)
                    tool_result["content"] = json.dumps(result, ensure_ascii=False) + (
                        "\n引用时复制箭头右侧的整段【…】，请保留调用编号和原文：\n" + "\n".join(options)
                        if options else "\n此返回没有可逐项引用的文本。")
                if call.get("id"):
                    tool_result["tool_call_id"] = call["id"]
                chat_messages.append(tool_result)
            if answer:
                break
        else:
            raise LLMError("工具调用次数达到上限，未生成最终回答")

        # 空回答不表示工具成功完成，保留重试入口。
        if not answer:
            raise LLMError("模型未返回有效回答，可重试并核对工具执行记录")
    except LLMError as exc:
        yield _sse_frame({"type": "error", "detail": f"模型服务不可用:{exc}"})
        return

    # 阶段 5: 逐段下发 + 落库 + 摘要记忆
    message_id = _save_assistant_message(conversation_id, answer, hits, question_id=messages[-1].id)
    if message_id is None:
        yield _sse_frame({"type": "error", "detail": "会话已更新，请重新打开查看"})
        return
    for i in range(0, len(answer), 24):
        yield _sse_frame({"type": "delta", "text": answer[i : i + 24]})
    _kick_summary_thread(conversation_id)
    done = {"type": "done", "citations": hits, "message_id": message_id}
    if uses_mcp:
        done["tool_references"] = tool_evidence.check_answer(answer, evidence_calls)
    yield _sse_frame(done)
