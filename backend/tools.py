import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

COMMANDS = {
    "生成报告": "create_report",
    "追加备注": "append_note",
    "模拟预警": "send_alert",
}


async def invoke(name, key, text):
    if name not in COMMANDS.values() or not 0 < len(text) <= 2000:
        raise ValueError
    server = StdioServerParameters(
        command=sys.executable, args=[str(Path(__file__).with_name("tool_server.py"))]
    )
    async with asyncio.timeout(25):
        async with stdio_client(server) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                available = [tool.name for tool in (await session.list_tools()).tools]
                if name not in available:
                    raise LookupError
                result = await session.call_tool(name, {"key": key, "text": text})
                if result.isError:
                    raise RuntimeError
                return result.content[0].text
