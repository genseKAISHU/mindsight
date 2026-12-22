"""经历对话：列出当前档案的来源，让模型挑选后再读取并回答。"""

import json
import re

from app.database import SessionLocal
from app.llm import LLMError, get_llm
from app.models.portfolio import Portfolio
from app.services.rag_service import _save_assistant_message, _sse_frame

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
        raise LLMError("回答引用缺失或超出本轮读取范围，未保存为有效回答")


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


def stream_portfolio_answer(conversation_id, portfolio_id, history, question, question_id):
    with SessionLocal() as db:
        doc = db.get(Portfolio, portfolio_id)
        if doc is None:
            yield _sse_frame({"type": "error", "detail": "经历档案不存在"})
            return
        title, entries, revision = doc.title, doc.entries, doc.revision
    catalog = [{"编号": i, "类型": e["kind"], "标题": e["title"], "摘要": e["content"][:90]} for i, e in enumerate(entries, 1)]
    yield _sse_frame({"type": "tool", "name": "list_sources", "summary": f"查找《{title}》中的 {len(entries)} 条来源"})
    citations = []
    try:
        llm = get_llm()
        numbers, method = choose_sources(llm, catalog, question, history) if catalog else ([], "无来源")
        named = named_files(entries, question)
        if len(named) > 4:
            raise LLMError("单次最多核对四份材料，请分开提问")
        numbers = list(dict.fromkeys([*named, *numbers]))[:4]
        # 分工口述能确认归属；贡献类问题还要独立核对工程材料。
        contribution = any(word in question for word in ("做了什么", "分工", "贡献", "负责", "简历"))
        selected_kinds = {entries[n - 1]["kind"] for n in numbers}
        if contribution and len(selected_kinds) == 1 and len(named) < 4:
            missing = "material" if "note" in selected_kinds else "note"
            remaining = [(i, item) for i, item in enumerate(catalog, 1) if item["类型"] == missing]
            if remaining:
                context = " ".join(entries[n - 1]["content"][:400] for n in numbers)
                subset = [dict(item, 编号=j) for j, (_, item) in enumerate(remaining, 1)]
                if missing == "material":
                    tool, purpose = "find_material", "按已查到的分工核对技术材料"
                else:
                    tool, purpose = "find_note", "查找记载本人和队友分工的笔记"
                yield _sse_frame({"type": "tool", "name": tool, "summary": purpose})
                extra, _ = choose_sources(llm, subset, f"{purpose}，只选最相关的一份。相关内容：{context}", [])
                if extra:
                    numbers = numbers[:3] + [remaining[extra[0] - 1][0]]
        if catalog and not numbers and getattr(llm, "supports_tools", False):
            raise LLMError("模型未返回有效的 read_sources 工具调用，请在设置中检查模型工具能力或重试")
        for n in numbers:
            e = entries[n - 1]
            citations.append({"portfolio_id": portfolio_id, "source_id": e["id"], "title": e["title"],
                              "revision": revision, "content": e["content"][:2400]})
            origin = "提问点名" if n in named else method
            yield _sse_frame({"type": "tool", "name": "read_sources", "summary": origin + " · " + e["title"]})
        if citations:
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
                raise LLMError("模型返回空答案")
            validate_answer_references(answer, citations)
            # 用户点名的文件必须能直接核对，即使模型遗漏了对它的说明。
            for i, n in enumerate(numbers, 1):
                if n in named and f"[{i}]" not in answer:
                    answer += f"\n\n点名材料原文 [{i}]\n{citations[i - 1]['content']}"
        else:
            answer = "这份经历还没有可引用的材料。可以先添加与问题有关的笔记或资料片段。"
    except LLMError as exc:
        yield _sse_frame({"type": "error", "detail": f"档案模型调用失败：{exc}"})
        return
    message_id = _save_assistant_message(conversation_id, answer, citations, question_id=question_id)
    if message_id is None:
        yield _sse_frame({"type": "error", "detail": "会话已更新，请重新打开查看最新回答"})
        return
    yield _sse_frame({"type": "delta", "text": answer})
    yield _sse_frame({"type": "done", "citations": citations, "message_id": message_id})
