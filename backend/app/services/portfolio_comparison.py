"""从可核对的表格和课堂、提交摘录直接构成对照答案。"""

import csv
import re
from dataclasses import dataclass
from decimal import Decimal
from itertools import combinations


@dataclass(frozen=True)
class MetricQuestion:
    model: str
    metric: str


@dataclass(frozen=True)
class EvidenceAnswer:
    lines: tuple[str, ...]
    missing: tuple[str, ...]

    def render(self) -> str:
        lines = list(self.lines)
        if self.missing:
            lines.append("现有摘录还缺：" + "、".join(self.missing) + "。")
        return "\n\n".join(lines)


def comparison_kind(question: str) -> MetricQuestion | str | None:
    model = re.search(r"([a-zA-Z][a-zA-Z0-9_.-]{0,63})\s*(?:的\s*)?基线", question)
    metric = re.search(r"(?<![\w-])(?:(?:macro|micro|weighted)[ -])?f1(?![\w-])|accuracy|precision|recall",
                       question, re.IGNORECASE | re.ASCII)
    if (model and metric and re.search(r"学习率|learning rate", question, re.I)
            and re.search(r"最高|最大|最优|最好", question) and re.search(r"比|差|提升", question)):
        return MetricQuestion(model[1], metric[0].replace(" ", "-"))
    if (re.search(r"课堂|例题|示例", question) and re.search(r"期末|提交|最终", question)
            and re.search(r"区别|差别|不同|对比|比较", question)
            and re.search(r"筛选|门槛|排序|前[十\d]|截断", question)):
        return "rules"
    return None


@dataclass(frozen=True)
class MetricRow:
    source: int
    label: str
    value: Decimal
    split: str
    dataset: str


def _metric_rows(sources, query: MetricQuestion):
    tuning, baseline = [], []
    for index, source in enumerate(sources, 1):
        title = source["title"]
        context = [title]
        header = []
        model_pattern = rf"(?<![\w.-]){re.escape(query.model)}(?![\w.-])"
        for line in source["content"].splitlines():
            line = line.strip()
            if line.startswith("|"):
                cells = [cell.strip() for cell in line.strip("|").split("|")]
            elif "," in line and not line.startswith("【"):
                try:
                    cells = [cell.strip() for cell in next(csv.reader([line], strict=True))]
                except csv.Error:
                    cells = []
            else:
                cells = []
            if cells and all(re.fullmatch(r"[:\-]+", cell) for cell in cells):
                continue
            if cells and cells[0].casefold() in {"学习率", "learning rate", "learning_rate", "模型", "model"}:
                header = [cell.casefold().replace(" ", "-") for cell in cells]
                continue
            if not header or len(cells) != len(header):
                header = []
                if line:
                    context.append(line)
                continue
            if query.metric.casefold() not in header:
                continue
            raw = cells[header.index(query.metric.casefold())]
            if not re.fullmatch(r"(?:[01](?:\.\d{1,30})?|\.\d{1,30})", raw):
                continue
            value = Decimal(raw)
            if not 0 <= value <= 1:
                continue
            section = " ".join(context[-5:])
            split = re.findall(r"测试集|验证集|训练集|test set|validation set|training set", section, re.I)
            dataset = re.findall(r"(?:数据集|dataset)\s*[：:]\s*([\w.-]+)", section, re.I)
            row = MetricRow(index, cells[0], value, split[-1].casefold() if split else "",
                            dataset[-1].casefold() if dataset else "")
            if header[0] in {"学习率", "learning-rate", "learning_rate"}:
                if (re.fullmatch(r"\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", row.label)
                        and re.search(model_pattern, section, re.I | re.ASCII)):
                    tuning.append(row)
            elif (row.label.casefold() == query.model.casefold()
                  and re.search(r"基线|baseline|模型(?:性能)?对比|model comparison", section, re.I)):
                baseline.append(row)
    return tuning, baseline


def _compatible(best: MetricRow, base: MetricRow) -> bool:
    if not best.split or best.split != base.split:
        return False
    if best.dataset or base.dataset:
        return bool(best.dataset and best.dataset == base.dataset)
    # 未明确数据集时，只在同一材料的实验章节内对照。
    return best.source == base.source


def _metric_answer(query, sources):
    tuning, baseline = _metric_rows(sources, query)
    best = max(tuning, key=lambda row: row.value, default=None)
    base = None
    if best:
        # 汇总表和论文可能存在舍入差异。允许在明确同口径的证据内使用等价精度。
        tolerance = Decimal("0.00005")
        comparable = [(row, ref) for row in tuning for ref in baseline
                      if row.label == best.label and abs(row.value - best.value) <= tolerance and _compatible(row, ref)]
        values = [ref.value for _, ref in comparable]
        if values and max(values) - min(values) <= tolerance:
            best, base = comparable[0]
    lines, missing = [], []
    if best:
        lines.append(f"已存学习率实验中，`{best.label}` 对应的 {query.metric} 最高，约 **{best.value:.4f}** [{best.source}]。")
    else:
        missing.append(f"{query.model} 的学习率实验及 {query.metric} 最高值")
    if base:
        difference = best.value - base.value
        label = "提高" if difference >= 0 else "降低"
        magnitude = abs(difference)
        citations = f"[{best.source}]" if best.source == base.source else f"[{best.source}][{base.source}]"
        lines.append(f"{query.model} 的同口径基线约 **{base.value:.4f}** [{base.source}]，"
                     f"绝对{label} **{magnitude:.4f}**，即 **{magnitude * 100:.2f} 个百分点** {citations}。")
    else:
        missing.append(f"可确认的 {query.model} 同口径基线 {query.metric}")
    return EvidenceAnswer(tuple(lines), tuple(missing))


def _classroom_rule(text: str):
    top = re.search(r"(?:前\s*([0-9]+|十)|top\s*([0-9]+))", text, re.I)
    if not top or "平均分" not in text or not re.search(r"课堂|例题|方案分析|示例", text):
        return None
    count = top[1] or top[2]
    notes = []
    if (re.search(r"ratings\.dat\s*[,，、]\s*movies\.dat", text, re.I)
            and not re.search(r"筛选|过滤|性别|男性|女性|年龄|users\.dat", text, re.I)):
        notes.append("所读例题对总体评分计算均分，未列出按用户群筛选。")
    notes.append(f"按平均分取前 {10 if count == '十' else count} 名。")
    if "查看评分次数" in text or "样本" in text:
        notes.append("例题还讨论样本过少时高分可能不可靠。")
    return "".join(notes)


def _submission_rules(text: str):
    code = re.sub(r"(?m)^\s*//[^\n]*$", "", text)
    filters = re.findall(r"(?m)^\s*\.filter\(([^\n]+)\)\s*(?://[^\n]*)?$", code)
    sort = re.search(r"(?m)^\s*\.sortBy\(([^,\n]+),\s*(true|false)\)\s*(?://[^\n]*)?$", code)
    if not filters or not sort:
        return {}
    rules = {}
    other_filters = []
    for predicate in filters:
        group = re.fullmatch(r'_\._2\s*==\s*"([MF])"', predicate.strip())
        count = re.fullmatch(r"_\._2\._2\s*(>=|>|<=|<|==)\s*(\d+)", predicate.strip())
        if group and re.search(rf"\b{'male' if group[1] == 'M' else 'female'}Users\w*\.join\(", code, re.I):
            people = "男性" if group[1] == "M" else "女性"
            rules["scope"] = f"只统计{people}用户的评分（`{predicate.strip()}`）。"
        elif count and re.search(r"totalScore\s*/\s*totalCount\s*,\s*totalCount", code):
            op = {">=": "至少", ">": "多于", "<=": "至多", "<": "少于", "==": "恰好"}[count[1]]
            rules["gate"] = f"每部电影需{op} {count[2]} 条评分记录（`{predicate.strip()}`）。"
        else:
            other_filters.append(predicate.strip().replace("`", ""))
    if other_filters:
        rules["filters"] = "其余筛选条件：" + "、".join(f"`{value}`" for value in other_filters) + "。"
    order = "降序" if sort[2] == "false" else "升序"
    key = "均分" if sort[1].strip() == "_._2" and re.search(r"=>\s*\(\w+,\s*avgScore,", code) else f"`{sort[1].strip()}`"
    rules["sort"] = f"按{key}{order}。"
    after_sort = code[sort.end():].strip()
    if re.fullmatch(r"\w+(?:\.(?:coalesce|repartition)\(\d+\))?\.saveAsTextFile\([^\n]+\)", after_sort):
        binding = re.search(r"\bval\s+(\w+)\s*=[^\n]*(?:\n[ \t]*\.[^\n]*)*\Z", code[:sort.start()].rstrip())
        if binding and after_sort.startswith(binding[1] + ".") and not re.search(r"\.(?:take|takeOrdered|limit|head)\(", code):
            rules["limit"] = "所读代码直接保存排序结果，未截前十。"
    if "limit" not in rules and (limit := re.search(r"\.(?:take|takeOrdered|limit)\(\s*(\d+)\s*\)", after_sort)):
        rules["limit"] = f"排序后有明确的取前 {limit[1]} 条操作。"
    return rules


def _rules_answer(sources):
    lines, missing = [], []
    classroom = None
    selected_rules = {}
    for index, source in enumerate(sources, 1):
        if classroom is None and (text := _classroom_rule(source["content"])):
            classroom = (index, text)
        rules = _submission_rules(source["content"])
        if len(rules) > len(selected_rules):
            selected_rules = rules
            submission_index = index
    if classroom:
        lines.append(f"**课堂例题**：{classroom[1]} [{classroom[0]}]")
    else:
        missing.append("课堂例题的评分范围和排序、截断规则")
    if selected_rules:
        lines.append(f"**期末提交**：{' '.join(selected_rules.values())} [{submission_index}]")
    for name, label in [("scope", "用户范围"), ("gate", "评分数量门槛"), ("sort", "排序方式"), ("limit", "是否截断")]:
        if name not in selected_rules:
            missing.append("提交代码的" + label)
    return EvidenceAnswer(tuple(lines), tuple(missing))


def assess(comparison, sources):
    return _metric_answer(comparison, sources) if isinstance(comparison, MetricQuestion) else _rules_answer(sources)


def reserve_slot(comparison, numbers, snapshots):
    """若四个首选仍不完整，先读覆盖最多的三份，给补查留下一个位置。"""
    if len(numbers) < 4 or not assess(comparison, snapshots(numbers)).missing:
        return numbers
    best = min(combinations(numbers, 3), key=lambda group: len(assess(comparison, snapshots(group)).missing))
    return list(best)


def supplement(comparison, numbers, source_count, snapshots):
    """本机筛选已登记摘录，只有实际用于回答的来源才计为已读。"""
    checked = list(numbers)
    while len(checked) < 4:
        missing = len(assess(comparison, snapshots(checked)).missing)
        if not missing:
            break
        candidates = ((len(assess(comparison, snapshots([*checked, n])).missing), n)
                      for n in range(1, source_count + 1) if n not in checked)
        score, best = min(candidates, default=(missing, None))
        if score >= missing:
            break
        checked.append(best)
    return checked[len(numbers):]
