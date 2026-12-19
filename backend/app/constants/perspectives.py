"""学习记录的三个洞察视角。"""

PERSPECTIVES = {
    "summary": {
        "name": "要点提炼", "icon": "✦", "desc": "提炼近期记录中的进展与结论",
        "system": "按主题概括进展和结论，每条引用一段原文，区分事实和推测。",
    },
    "tasks": {
        "name": "待办提取", "icon": "☑", "desc": "找出尚待完成的事项",
        "system": "提取原文明确提到且尚未完成的事项，引用依据。缺失的负责人和期限留空。",
    },
    "connections": {
        "name": "关联发现", "icon": "⇄", "desc": "找出不同记录之间的联系",
        "system": "找出不同记录之间的方法或主题关联，分别引用两边的依据，标明待验证的联系。",
    },
}


def perspective_keys() -> list[str]:
    return list(PERSPECTIVES)
