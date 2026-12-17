"""Start the MCP server, list its tools and call one, just as an agent would.

Uses live Alpaca data and places no orders. Run from the project folder:
    uv run python scripts/check_mcp.py
"""

import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = StdioServerParameters(
    command=sys.executable, args=["-m", "algoninja.mcp_servers.market_analytics"]
)


# The MCP library is asynchronous, so this is one place where we need async.
async def main() -> None:
    async with stdio_client(SERVER) as (read, write), ClientSession(read, write) as session:
        await session.initialize()

        tools = await session.list_tools()
        print("Tools:", [tool.name for tool in tools.tools])

        result = await session.call_tool("analyze_symbol", {"symbol": "AAPL"})
        print("Failed:" if result.isError else "Result:", result.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
