"""经历对话：列出当前档案的来源，让模型挑选后再读取并回答。"""

import json
import logging
import re
from time import perf_counter_ns

from app.llm import LLMError, get_llm, read_chat_config
from app.llm.telemetry import elapsed_ms, measure
from app.schemas.chat import AttemptEvidenceCheck
from app.services import portfolio_attempts, portfolio_comparison
from app.services.rag_service import _sse_frame

logger = logging.getLogger(__name__)

READ = {"type": "function", "function": {
    "name": "read_sources", "description": "同时读取能回答问题的来源，个人贡献需兼顾分工笔记与对应技术材料。",
    "parameters": {"type": "object", "properties": {
        "numbers": {"type": "array", "items": {"type": "integer"}, "description": "目录编号，最多四个"}
    }, "required": ["numbers"]}
}}


def choose_sources(llm, catalog, question, history):
    messages = [{"role": "system", "content": "你是档案检索员。根据问题调用 read_sources，选最相关的来源。有关个人贡献的问题优先分工和相关技术材料。"},
                *history[-4:], {"role": "user", "content": json.dumps(catalog, ensure_ascii=False) + "\n" + question}]
    if getattr(llm, "supports_tools", False):
        response = llm.chat_raw(messages, tools=[READ])
        calls = response.get("tool_calls") if isinstance(response, dict) else None
        if not isinstance(calls, list):
            return [], "未选中来源"
        for call in calls:
            fn = call.get("function") if isinstance(call, dict) else None
            if not isinstance(fn, dict):
                continue
            if fn.get("name") != "read_sources":
                continue
            args = fn.get("arguments")
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError:
                    continue
            nums = args.get("numbers") if isinstance(args, dict) else None
            if isinstance(nums, list):
                chosen = list(dict.fromkeys(n for n in nums if type(n) is int and 1 <= n <= len(catalog)))
                if chosen:
                    return chosen[:4], "模型选材"
    return [], "未选中来源"


def validate_answer_references(answer, citations):
    """只核对编号是否属于本轮已读取来源，语义支持度另行评测。"""
    numbers = re.findall(r"\[([0-9]+)\]", answer)
    allowed = {str(i) for i in range(1, len(citations) + 1)}
    if not numbers or not set(numbers).issubset(allowed):
        raise LLMError("回答引用缺失或超出本轮读取范围，未保存为有效回答", code="invalid_references")


def named_files(entries, question):
    """只识别提问中明确写出的唯一文件名，避免同名文件归错出处。"""
    matches = {}
    for number, entry in enumerate(entries, 1):
        if entry["kind"] != "material":
            continue
        path = (entry.get("location") or "").replace("\\", "/").casefold()
        filename = path.rsplit("/", 1)[-1]
        if not re.fullmatch(r"[^/:?]+\.\w+", filename):
            continue
        if re.search(r"(?<![\w.])" + re.escape(filename) + r"(?![\w.])", question, re.I | re.ASCII):
            matches.setdefault(filename, []).append((path, number))
    selected = []
    for items in matches.values():
        shortest = min((path for path, _ in items), key=len)
        if all(path == shortest or path.endswith("/" + shortest) for path, _ in items):
            selected.extend(number for _, number in items)
    return selected


def stream_portfolio_answer(conversation_id, portfolio_id, history, question, question_id, attempt_id=None):
    model = read_chat_config()
    attempt, archive = portfolio_attempts.claim(conversation_id, question_id, attempt_id, model)
    if archive is None:
        yield _sse_frame({"type": "state", "detail": attempt.detail if attempt else None})
        return
    title, entries, revision = archive
    identity = (conversation_id, question_id, attempt.id)
    finished = False

    def snapshots(numbers, limit=2400):
        selected = [entries[number - 1] for number in numbers]
        return [{"portfolio_id": portfolio_id, "source_id": entry["id"], "title": entry["title"],
                 "revision": revision, "content": entry["content"][:limit]}
                for entry in selected]

    try:
        started = perf_counter_ns()
        catalog = [{"编号": i, "类型": e["kind"], "标题": e["title"], "摘要": e["content"][:90]}
                   for i, e in enumerate(entries, 1)]
        yield _sse_frame({"type": "tool", "name": "list_sources", "duration_ms": elapsed_ms(started),
                          "summary": f"查找《{title}》中的 {len(entries)} 条来源"})
        llm = get_llm(chat_config=model)
        numbers, method = choose_sources(llm, catalog, question, history) if catalog else ([], "无来源")
        named = named_files(entries, question)
        if len(named) > 4:
            raise LLMError("单次最多核对四份材料，请分开提问", code="too_many_named_sources")
        numbers = list(dict.fromkeys([*named, *numbers]))[:4]
        # 分工口述能确认归属；贡献类问题还要独立核对工程材料。
        contribution = any(word in question for word in ("做了什么", "分工", "贡献", "负责", "简历"))
        comparison = portfolio_comparison.comparison_kind(question) if not named and not contribution else None
        selected_kinds = {entries[n - 1]["kind"] for n in numbers}
        if contribution and len(selected_kinds) == 1 and len(named) < 4:
            missing = "material" if "note" in selected_kinds else "note"
            remaining = [(i, item) for i, item in enumerate(catalog, 1) if item["类型"] == missing]
            if remaining:
                excerpts = snapshots(numbers[:3], limit=400)
                if not portfolio_attempts.checkpoint(*identity, "selection", excerpts):
                    yield _sse_frame({"type": "state"})
                    return
                context = " ".join(excerpt["content"] for excerpt in excerpts)
                subset = [dict(item, 编号=j) for j, (_, item) in enumerate(remaining, 1)]
                if missing == "material":
                    tool, purpose = "find_material", "按已查到的分工核对技术材料"
                else:
                    tool, purpose = "find_note", "查找记载本人和队友分工的笔记"
                yield _sse_frame({"type": "tool", "name": tool, "summary": purpose})
                with measure("tool", tool) as step:
                    step["detail"] = purpose
                    extra, _ = choose_sources(llm, subset, f"{purpose}，只选最相关的一份。相关内容：{context}", [])
                if extra:
                    numbers = numbers[:3] + [remaining[extra[0] - 1][0]]
        if catalog and not numbers and comparison is None:
            raise LLMError("模型未能选出有效来源", code="no_sources_selected")
        check = None
        comparison_answer = None
        added = []
        if comparison is not None:
            numbers = portfolio_comparison.reserve_slot(comparison, numbers, snapshots)
            initial = portfolio_comparison.assess(comparison, snapshots(numbers))
            if initial.missing:
                with measure("tool", "supplement_evidence") as step:
                    added = portfolio_comparison.supplement(comparison, numbers, len(entries), snapshots)
                    step["detail"] = "定向补查 · " + "、".join(initial.missing)
                numbers = [*numbers, *added]
            comparison_answer = portfolio_comparison.assess(comparison, snapshots(numbers)) if added else initial
            check = AttemptEvidenceCheck(requested=list(initial.missing), remaining=list(comparison_answer.missing),
                                         added_source_ids=[entries[n - 1]["id"] for n in added])
        citations = []
        for n in numbers:
            with measure("tool", "read_sources") as step:
                citation = snapshots([n])[0]
                step["detail"] = citation["title"]
                citations.append(citation)
        if not portfolio_attempts.checkpoint(*identity, "answer", citations, evidence_check=check):
            yield _sse_frame({"type": "state"})
            return
        for n, citation in zip(numbers, citations):
            if check and check.requested and n == (added[0] if added else None):
                yield _sse_frame({"type": "tool", "name": "supplement_evidence", "measured": True,
                                  "summary": "定向补查 · " + "、".join(check.requested)})
            origin = "定向补查" if n in added else "提问点名" if n in named else method
            yield _sse_frame({"type": "tool", "name": "read_sources", "measured": True, "summary": origin + " · " + citation["title"]})
        if check and check.requested and not added:
            yield _sse_frame({"type": "tool", "name": "supplement_evidence", "measured": True, "summary": "定向补查未找到可用依据"})
        if comparison_answer is not None:
            answer = comparison_answer.render()
            if comparison_answer.lines:
                validate_answer_references(answer, citations)
        elif citations:
            evidence = "\n".join(f"[{i}] {c['title']}\n{c['content']}" for i, c in enumerate(citations, 1))
            instructions = ("你是经历档案助手。仅依据下列资料和用户明确补充的事实回答。每项事实注明[编号]。"
                            "逐份回答用户点名的文件能说明什么，并注明对应编号。资料不足时说明缺少什么并提出具体问题。"
                            "仅有文件路径或标题的记录只能证明材料被登记，不能推断其正文内容。回答在250字内。")
            if contribution:
                instructions += "分清本人、共同负责与队友工作。工程代码能证明模块存在，不能证明作者。"
            messages = [{"role": "system", "content": instructions},
                        *history[-6:], {"role": "user", "content": f"档案：{title}\n资料：\n{evidence}\n问题：{question}"}]
            answer = llm.chat_complete(messages).strip()
            if not answer:
                raise LLMError("模型返回空答案", code="empty_answer")
            validate_answer_references(answer, citations)
            # 用户点名的文件必须能直接核对，即使模型遗漏了对它的说明。
            for i, n in enumerate(numbers, 1):
                if n in named and f"[{i}]" not in answer:
                    answer += f"\n\n点名材料原文 [{i}]\n{citations[i - 1]['content']}"
        else:
            answer = "这份经历还没有可引用的材料。可以先添加与问题有关的笔记或资料片段。"
        result = portfolio_attempts.finish(*identity, answer=answer)
        finished = True
        if result is None:
            yield _sse_frame({"type": "state"})
            return
        yield _sse_frame({"type": "delta", "text": answer})
        yield _sse_frame({"type": "done", "citations": citations, "message_id": result.answer_id})
    except Exception as exc:
        code = exc.code if isinstance(exc, LLMError) else "internal_error"
        if code == "internal_error":
            logger.warning("经历问答处理失败（%s）", type(exc).__name__)
        result = portfolio_attempts.finish(*identity, error_code=code)
        finished = True
        yield _sse_frame({"type": "error", "detail": result.detail} if result else {"type": "state"})
    finally:
        if not finished:
            portfolio_attempts.finish(*identity)
