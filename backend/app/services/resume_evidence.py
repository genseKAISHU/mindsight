"""课程复盘笔记中，版本说明与各个 Notebook 的已存输出须一起引用。"""
import re

VERSION_PENDING = "提交版本待确认。"


def resume_evidence(question, lines):
    if "简历" not in question or not lines or not lines[0].startswith("报告：") or VERSION_PENDING not in lines:
        return None
    # 优先保留每项输出与文件的绑定；源码、跳转链接不作为成绩。
    items = []
    def add(number, value):
        items.append(f"{number}  {value}")
    marker = next(i for i, line in enumerate(lines, 1) if line == VERSION_PENDING)
    add(marker, VERSION_PENDING)
    for i, line in enumerate(lines):
        if line.startswith("本人补充分工："):
            add(i+1, line[:240])
        if line not in {"报告对应文件", "待归属候选"}:
            continue
        end = next((j for j in range(i+1, len(lines)) if lines[j] in {"报告对应文件", "待归属候选"}), len(lines))
        locator = next((j for j in range(i+1,end) if re.search(r"\.ipynb · 第 \d+ 个代码单元格$", lines[j], re.I)), None)
        if locator is None:
            continue
        output = next((j for j in range(locator+1,end) if lines[j] == "已保存输出："), None)
        if output is None:
            continue
        add(i+1, line)
        add(locator+1, lines[locator].rsplit('/',1)[-1][:260])
        add(output+1, lines[output])
        for j in range(output+1,min(end,output+3)):
            if not lines[j].strip(): break
            add(j+1, lines[j][:180])
    # 超限时保留完整行和版本边界，避免把截断的数字当成完整输出。
    kept = []
    size = 0
    for item in items:
        if size + len(item) + 1 > 2400:
            break
        kept.append(item)
        size += len(item) + 1
    return "\n".join(kept)


def pending_resume(sources):
    paragraphs = ["这批档案收录了以下课程实验。"]
    for i,s in enumerate(sources,1):
        lines = [line.partition("  ") for line in s["content"].splitlines()]
        marker = next(n for n,_,v in lines if v == VERSION_PENDING)
        paragraphs.append(f"**{s['title']}** [{i}] 第 {marker} 行：提交版本待确认。")
        locator = None
        output = False
        role = ""
        seen = False
        for n,_,line in lines:
            if line.startswith("本人补充分工："):
                paragraphs.append(f"{line} [{i}] 第 {n} 行")
            elif line in {"报告对应文件","待归属候选"}:
                role, output, locator = line,False,None
            elif ".ipynb · " in line.lower():
                locator = line
            elif line == "已保存输出：":
                output = True
            elif output and locator:
                paragraphs.append(f"- {role} {locator}：`{line}` [{i}] 第 {n} 行")
                seen = True
        if not seen:
            paragraphs.append("本次摘录未提供可引用的运行结果。")
    paragraphs.append("简历中可先列为相关课程实验主题。要把某个数值写成自己的业绩，还需把该输出与本人提交版本及具体负责的工作对应起来。")
    return "\n\n".join(paragraphs)
