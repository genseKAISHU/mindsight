"""只从本次调用保存的返回生成可引用位置。旧明细可在读取时投影。"""
import json
import re


def rows(step):
    result = step.get("result")
    if not isinstance(result, dict) or "error" in result or step.get("status") in ("blocked", "failed"):
        return []
    tool = step.get("tool")
    if tool == "search_text" and isinstance(result.get("hits"), list):
        return [dict(key=f"H{i}", label="搜索命中 · 仅位置", text=f"{hit['path']}:{hit['line']}")
                for i, hit in enumerate(result["hits"], 1)
                if isinstance(hit, dict) and isinstance(hit.get("path"), str) and type(hit.get("line")) is int]
    if tool == "read_lines" and isinstance(result.get("lines"), list):
        start = result.get("start")
        if (type(start) is not int or start < 1 or not isinstance(result.get("path"), str)
                or result.get("end") != start + len(result["lines"]) - 1):
            return []
        return [dict(key=f"L{n}", label=f"{result['path']} · 第 {n} 行", text=line)
                for n, line in enumerate(result["lines"], start) if isinstance(line, str)]
    return [dict(key=f"F{i}", label=str(field), text=value if isinstance(value, str)
                 else json.dumps(value, ensure_ascii=False, separators=(",", ":")))
            for i, (field, value) in enumerate(sorted(result.items()), 1)]


def reference_options(step):
    options = []
    for row in rows(step):
        text = row["text"].strip()
        if not text or len(text) > 400 or "】" in text or "\n" in text:
            continue
        marker = f"【{step['evidence_id']}/{row['key']}｜{text}】"
        options.append(f"{row['label']} → {marker}")
    return options


def check_answer(answer, calls):
    checked = []
    for match in re.finditer(r"【([^【】\n]{1,600})】", answer):
        token = match[1]
        if not token.startswith("E") or "/" not in token:
            continue
        ref, _, quote = token.partition("｜")
        eid, _, key = ref.partition("/")
        step = calls.get(eid)
        row = next((r for r in rows(step) if r["key"] == key), None) if step else None
        item = {"marker": match[0]}
        if step is None:
            item["reason"] = "本次运行没有这次调用"
        elif row is None:
            item["reason"] = "该位置不在保存的返回中"
        elif not quote.strip() or quote.strip() != row["text"].strip():
            item["reason"] = "所引文字与该位置的工具原文不一致"
        else:
            item.update(evidence_id=eid, key=key, label=row["label"])
        checked.append(item)
    return checked


def public_run(run):
    return {**run, "steps": [{**s, "evidence_rows": rows(s)} if "result" in s else s
                             for s in run["steps"]]}
