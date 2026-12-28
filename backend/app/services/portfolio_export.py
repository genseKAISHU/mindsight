"""从已保存经历生成独立可读的 Markdown。"""

import re


CATEGORIES = {"course": "课程", "competition": "竞赛", "project": "项目", "research": "科研", "other": "其他"}
LOCATOR = re.compile(r"^.+ · (L\d+[–-]\d+|第 \d+ (?:页|张幻灯片|个单元格(?:（[^）]+）)?)|正文第 \d+ 段)$")


def _heading(value):
    return re.sub(r"([\\`*_{}\[\]()<>#!|&])", r"\\\1", " ".join(value.split()))


def _literal(value):
    """用户内容按原文输出，围栏长于内容中的反引号。"""
    fence = "`" * max(3, 1 + max((len(run) for run in re.findall(r"`+", value)), default=0))
    return f"{fence}text\n{value}\n{fence}"


def _excerpt(value, paths):
    first, separator, tail = value.partition("\n")
    locator = LOCATOR.fullmatch(first.removesuffix("\r"))
    if not paths and locator:
        return locator[1] + separator + tail
    return value


def render(doc, options):
    entries = {entry["id"]: entry for entry in doc.entries}
    candidates = doc.candidates or []
    entry_ids = {str(uid) for uid in options.entry_ids}
    if entry_ids - entries.keys() or any(i >= len(candidates) for i in options.candidate_indices):
        raise ValueError("档案中已找不到部分所选内容，请重新预览")

    lines = [f"# {_heading(doc.title)}", f"档案版本：{doc.revision} · 更新：{doc.updated_at:%Y-%m-%d %H:%M}"]
    if doc.categories:
        lines.append("分类：" + "、".join(CATEGORIES.get(key, key) for key in doc.categories))
    if options.overview and doc.overview:
        lines.extend(["## 经历概况", _literal(doc.overview)])
    for kind, name in (("note", "笔记"), ("material", "材料")):
        selected = [entry for entry in doc.entries if entry["kind"] == kind and entry["id"] in entry_ids]
        if selected:
            lines.append(f"## {name}")
        for entry in selected:
            lines.extend([f"### {_heading(entry['title'])}", _literal(_excerpt(entry["content"], options.paths))])
            if options.paths and entry.get("location"):
                lines.extend(["原登记位置", _literal(entry["location"])])
            if current := entry.get("current_location"):
                if options.paths:
                    lines.extend(["当前登记位置", _literal(f"{current['root']}/{current['path']}")])
                else:
                    lines.append("已重新定位原件。")
    if options.candidate_indices or (options.draft and doc.draft):
        lines.append("## 草稿")
    if options.draft and doc.draft:
        lines.extend(["### 手写草稿", _literal(doc.draft)])
    for index in sorted(set(options.candidate_indices)):
        candidate = candidates[index]
        purpose = "简历表述" if candidate["purpose"] == "resume" else "经验归纳"
        origin = candidate.get("answer_origin")
        if origin:
            lines.extend(["### 模拟验收 · 简历草稿" if origin["simulation"] else "### 简历草稿",
                          "人工改写", _literal(candidate["text"]), "依据（回答时的快照）"])
            for proof in origin["evidence"]:
                value = proof["value"]
                if not options.paths and proof["label"] == "提交版本":
                    value = value.replace("本人核对版本：","").replace(chr(92),"/").rsplit("/",1)[-1]
                lines.append(_literal(f"{proof['label']} · 第 {proof['line']} 行：{value}"))
            continue
        lines.extend([f"### 草稿 {index + 1} · {purpose}", _literal(candidate["text"])])
        for number, source in enumerate([candidate, *candidate.get("additional_sources", [])], 1):
            entry = entries.get(source["source_id"])
            status = "当前来源已移除，以下为历史摘录。" if entry is None else "以下为生成时摘录。"
            if entry is not None and entry["title"] != source["source_title"]:
                status += f" 当前标题：{_heading(entry['title'])}。"
            lines.extend([f"#### 依据 [{number}] · {_heading(source['source_title'])} · 版本 {candidate['revision']}",
                          status, _literal(_excerpt(source["excerpt"], options.paths))])
    return "\n\n".join(lines) + "\n"
