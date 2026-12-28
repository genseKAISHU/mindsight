"""独立的只读日历 MCP 服务。"""
from datetime import date
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

server = FastMCP("mindsight-calendar")


@server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def calendar_lookup(iso_date: str) -> dict[str, str | int]:
    """查询指定日期是星期几及所在 ISO 周，iso_date 格式为 YYYY-MM-DD。"""
    day = date.fromisoformat(iso_date)
    if day.isoformat() != iso_date:
        raise ValueError("需要 YYYY-MM-DD 日期")
    year, week, weekday = day.isocalendar()
    return {"date": iso_date, "weekday": "星期" + "一二三四五六日"[weekday-1], "iso_year": year, "iso_week": week}


if __name__ == "__main__":
    server.run(transport="stdio")
