"""课程复盘笔记中，版本说明与各个 Notebook 的已存输出须一起引用。"""
import re

VERSION_PENDING = "提交版本待确认。"


def submitted_path(line):
    match = re.fullmatch(r"本人核对版本：(.+\.ipynb) · 提交版", line, re.I)
    return match.group(1) if match else None


def resume_evidence(question, lines):
    if "简历" not in question or not lines or not lines[0].startswith("报告："):
        return None
    # 优先保留每项输出与文件的绑定；源码、跳转链接不作为成绩。
    items = []
    def add(number, value):
        items.append(f"{number}  {value}")
    markers = [(i,v) for i,v in enumerate(lines,1) if v == VERSION_PENDING or submitted_path(v)]
    if not markers:
        return None
    for i,v in markers:
        add(i,v)
    for i,line in enumerate(lines,1):
        if line.startswith("本人补充分工："):
            add(i,line)
    for i, line in enumerate(lines):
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
        add(locator+1, lines[locator])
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


def course_resume(sources):
    paragraphs = ["这批档案收录了以下课程实验。"]
    for i, source in enumerate(sources, 1):
        lines = [line.partition("  ") for line in source["content"].splitlines()]
        submitted = {submitted_path(v):n for n,_,v in lines if submitted_path(v)}
        duties = [(n,v.removeprefix("本人补充分工：").strip()) for n,_,v in lines if v.startswith("本人补充分工：")]
        pending = next((n for n,_,v in lines if v == VERSION_PENDING), None)
        paragraphs.append(f"**{source['title']}** [{i}]")
        if pending:
            paragraphs.append(f"提交版本待确认。[{i}] 第 {pending} 行")
        locator = None
        output = False
        role = ""
        seen = False
        usable = []
        for n,_,v in lines:
            if v in {"报告对应文件","待归属候选"}:
                role, output, locator = v,False,None
            elif re.search(r"\.ipynb · 第 \d+ 个代码单元格$",v,re.I):
                locator = v
            elif v == "已保存输出：":
                output = True
            elif output and locator:
                path = locator.rsplit(" · 第",1)[0]
                paragraphs.append(f"- {role} {locator.rsplit('/',1)[-1]}：`{v}` [{i}] 第 {n} 行")
                seen = True
                if (not pending and path in submitted and len(duties)==1 and duties[0][1]
                        and len(submitted)==1 and re.search(r"\d",v) and ":" in v):
                    usable.append((path,n,v))
        if not seen:
            paragraphs.append("本次摘录未提供可引用的运行结果。")
        if usable:
            path = usable[0][0]
            duty_line,duty = duties[0]
            readings = "；".join(v for _,_,v in usable)
            paragraphs.append(f"可用于简历的表述（按本人确认范围）：{duty.rstrip('。')}。提交版保存的输出为 {readings}。"
                              f" [{i}] 版本第 {submitted[path]} 行，分工第 {duty_line} 行，输出第 {usable[0][1]} 行。")
        else:
            paragraphs.append("可作为课程实验主题。当前证据没有将可引用的量化业绩与本人提交版本及具体负责的工作同时对应起来。")
    return "\n\n".join(paragraphs)
