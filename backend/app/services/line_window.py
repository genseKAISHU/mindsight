"""从本轮用户指定的命中上下文及实际搜索结果计算行窗口。"""
import re
from dataclasses import dataclass

NUMBER = r"(?:[0-9]{1,4}|[零一二两三四五六七八九十]{1,3})"
WINDOW = re.compile(
    rf"命中行\s*(?:和|及|与|以及|的)?\s*(之前|之后|前后各|前|后)\s*({NUMBER})\s*行"
)
DIGITS = dict(zip("零一二三四五六七八九", range(10)), 两=2)


def count(text):
    if text.isascii():
        return int(text)
    if text in DIGITS:
        return DIGITS[text]
    if re.fullmatch("[一二两三四五六七八九]?十[一二三四五六七八九]?", text):
        tens, units = text.split("十")
        return DIGITS.get(tens, 1) * 10 + DIGITS.get(units, 0)
    return None


@dataclass
class Window:
    phrase: str
    before: int
    after: int


def requested_window(question):
    matches = list(WINDOW.finditer(question))
    if not matches:
        return None
    m = matches[0]
    n = count(m[2])
    if (len(matches) != 1 or n is None
            or re.search(r"不要|不必|无需|不包?含|不读|排除|或者|或(?:之前|之后|前|后)|改为|改成", question)
            or re.match(r"\s*(?:及|和|与|、|或|以及)?\s*(?:之?[前后]|下|上)\s*[0-9零一二两三四五六七八九十]", question[m.end():])):
        return Window(question, -1, -1)
    return Window(m[0], n if "前" in m[1] else 0, n if "后" in m[1] else 0)


def check(window, question, searches, proposed):
    """searches 仅含同一登记服务、同一尝试内成功完成的搜索。"""
    audit = {"requirement": window.phrase, "proposed": proposed, "executed": None}

    def block(reason):
        return {**audit, "decision": "blocked", "reason": reason}

    if window.before < 0:
        return block("行范围有多个解释，请明确指定前后各几行。")
    if not searches:
        return block("缺少本轮搜索结果，请先搜索再选择命中位置。")
    # 精确匹配用户写出的字面搜索词；模型自行缩短搜索词会改变锚点。
    terms = re.findall(r"(?:搜索|搜)(?!索|工具)(?:字面关键词|关键词)?\s*([^，,。；;\n]+)", question)
    terms = [term.strip().strip("“”「」\"'`").casefold() for term in terms]
    locations = set()
    for search in searches:
        key = search["arguments"].get("keyword", "")
        result = search["result"]
        if not key or terms != [key.casefold()] or result.get("truncated"):
            return block("搜索词或完整命中清单无法从本轮要求核对，请指定文件和行号。")
        locations.update((h["path"], h["line"]) for h in result["hits"])
    audit["hits"] = [{"path": path, "line": line} for path, line in sorted(locations)]
    if len(locations) > 1:
        selected = [(p, n) for p, n in locations if re.search(
            r"(?:选择|指定)\s*" + re.escape(p) + r"[:：]" + str(n) + r"(?!\d)", question)]
        if len(selected) != 1:
            return block("有多个命中，请选择文件和行号：" + "、".join(f"{p}:{n}" for p, n in sorted(locations)))
        path, line = selected[0]
    elif locations:
        path, line = next(iter(locations))
    else:
        return block("没有搜索命中，无法定位。")
    audit["anchor"] = {"path": path, "line": line}
    if proposed.get("path") != path:
        return block("模型提议的文件与搜索命中不一致，请确认目标文件。")
    if (set(proposed) != {"path", "start", "end"} or type(proposed["start"]) is not int
            or type(proposed["end"]) is not int):
        return block("读取参数不完整，仅支持校正明确的整数行范围。")
    start = max(1, line - window.before)
    end = line + window.after
    if end - start + 1 > 12:
        return block("所需范围超过单次最多 12 行，请缩小范围。")
    actual = dict(path=path, start=start, end=end)
    return {**audit, "executed": actual, "decision": "matched" if actual == proposed else "corrected",
            "reason": "已到文件开头，前文不足。" if line - window.before < 1 else ""}
