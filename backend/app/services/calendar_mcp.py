"""通过标准输入输出连接随应用安装的日历服务。"""
import asyncio
import sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

NAME = "calendar_lookup"
SERVER = Path(__file__).with_name("calendar_mcp_server.py")


async def _request(args):
    params = StdioServerParameters(command=sys.executable, args=["-I", "-X", "utf8", str(SERVER)])
    async with asyncio.timeout(15), stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            if args is None:
                tools = (await session.list_tools()).tools
                tool = next(t for t in tools if t.name == NAME and t.annotations and t.annotations.readOnlyHint)
                return {"type": "function", "function": {"name": NAME, "description": tool.description,
                                                         "parameters": tool.inputSchema}}
            result = await session.call_tool(NAME, args)
            if result.isError or result.structuredContent is None:
                return {"error": "日历查询失败，请核对日期"}
            return result.structuredContent


def request(args=None):
    return asyncio.run(_request(args))
