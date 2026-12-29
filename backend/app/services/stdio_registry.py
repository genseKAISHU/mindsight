"""本机可信启动配置独立保存；会话只持有已发现工具的版本快照。"""
import asyncio
import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

DB = Path(__file__).resolve().parents[2] / "stdio-registry.local"


def course_reader_config():
    return {"command": sys.executable,
            "args": ["-I", "-X", "utf8", str(Path(__file__).with_name("course_reader_mcp.py").resolve())]}


def is_course_reader(row):
    preset = course_reader_config()
    return row.get("command") == preset["command"] and row.get("args") == preset["args"]


def connection():
    db = sqlite3.connect(DB, timeout=5)
    db.execute("CREATE TABLE IF NOT EXISTS servers(id TEXT PRIMARY KEY, config TEXT, version TEXT, tools TEXT)")
    return db


def servers():
    with closing(connection()) as db:
        return [dict(id=i, version=v, tools=json.loads(t), **json.loads(c))
                for i, c, v, t in db.execute("SELECT id, config, version, tools FROM servers ORDER BY rowid")]


def save(config, identifier=None, previous=None):
    rev = uuid4().hex
    with closing(connection()) as db, db:
        if identifier:
            if not db.execute("UPDATE servers SET config=?,version=?,tools='[]' WHERE id=? AND version=?",
                              (json.dumps(config), rev, identifier, previous)).rowcount:
                raise ValueError("服务配置已变化，请刷新")
        else:
            identifier = uuid4().hex
            db.execute("INSERT INTO servers VALUES(?,?,?, '[]')", (identifier, json.dumps(config), rev))
    return identifier


class ToolChanged(ValueError):
    """授权失效，当前提问必须重新选择工具。"""


def current(identifier, version):
    for row in servers():
        if row["id"] == identifier and row["version"] == version:
            return row
    raise ToolChanged("服务配置已变化，请重新发现并勾选工具")


async def exchange(row, grant=None, arguments=None):
    params = StdioServerParameters(command=row["command"], args=row["args"],
                                   env={"MINDSIGHT_COURSE_ROOT": row["root"]})
    stage = "启动与握手"
    try:
        async with asyncio.timeout(18), stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                stage = "发现工具"
                tools = []
                cursor = None
                while True:
                    page = await session.list_tools(cursor=cursor)
                    for t in page.tools:
                        tools.append(dict(name=t.name, description=t.description or "", schema=t.inputSchema,
                                          readonly=bool(t.annotations and t.annotations.readOnlyHint)))
                    cursor = page.nextCursor
                    if not cursor:
                        break
                if grant is None:
                    return tools
                if grant["tool"] not in tools:
                    raise ToolChanged("工具定义已变化，请重新发现并选择")
                stage = "调用工具"
                result = await session.call_tool(grant["tool"]["name"], arguments)
                value = result.structuredContent
                if value is None:
                    value = [c.text for c in result.content if c.type == "text"]
                    if len(value) == 1:
                        try:
                            value = json.loads(value[0])
                        except json.JSONDecodeError:
                            value = value[0]
                raw = json.dumps(value, ensure_ascii=False)
                clipped = len(raw) > 2200
                if clipped:
                    value = {"excerpt": raw[:2200]}
                return ({"error": value} if result.isError else value), clipped
    except Exception as exc:
        cause = exc
        while isinstance(cause, BaseExceptionGroup) and cause.exceptions:
            cause = cause.exceptions[0]
        if isinstance(cause, ToolChanged):
            raise cause
        raise ValueError(f"MCP {stage}失败（{type(cause).__name__}），请核对启动程序、参数和服务状态") from exc


def discover(identifier, version):
    tools = asyncio.run(exchange(current(identifier, version)))
    with closing(connection()) as db, db:
        if not db.execute("UPDATE servers SET tools=? WHERE id=? AND version=?",
                          (json.dumps(tools), identifier, version)).rowcount:
            raise ValueError("配置已变化，请重新测试")
    return tools


def grants_for(choices):
    grants = []
    for choice in choices:
        row = current(choice.server, choice.version)
        tool = next((t for t in row["tools"] if t["name"] == choice.tool and t["readonly"]), None)
        if tool is None or fingerprint(tool) != choice.signature:
            raise ValueError("所选工具已变化或未声明只读，请重新选择")
        grants.append(dict(server=row["id"], version=row["version"], label=row["label"], root=row["root"], tool=tool))
    return grants


def fingerprint(tool):
    return hashlib.sha256(json.dumps(tool, sort_keys=True).encode()).hexdigest()


def alias(grant):
    suffix = ''.join(c if c.isascii() and c.isalnum() else '_' for c in grant["tool"]["name"])[:40]
    key = hashlib.sha256((grant["server"] + ":" + grant["tool"]["name"]).encode()).hexdigest()[:16]
    return f"mcp_{key}_{suffix}"


def invoke(grant, arguments):
    row = current(grant["server"], grant["version"])
    if grant["tool"] not in row["tools"] or not grant["tool"]["readonly"]:
        raise ToolChanged("该工具已经变化，请重新选择")
    return asyncio.run(exchange(row, grant, arguments))
