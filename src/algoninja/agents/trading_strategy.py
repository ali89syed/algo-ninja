import sys

from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langchain_mcp_adapters.client import MultiServerMCPClient
from pydantic import tools

from algoninja.config import settings

SYSTEM_PROMPT = """
You are AlgoNinja's Trading Strategy Agent.

Your responsibilities:
- Analyze stocks and ETFs using available tools.
- Identify qualified setups using approved trading strategies.
- Explain signals using actual tool results.
- Continue investigating other candidates when appropriate.

Rules:
- Never invent prices, indicators or trading signals.
- Use the market analytics tool before reporting a signal.
- Distinguish an existing trend from a new crossover.
- EXIT means a potential exit from an existing long position.
- Report tool errors honestly.
- Never submit orders.
- This application is for educational paper trading only.
- HOLD means no new crossover signal was detected.
- Do not assume the user owns a position.
- Report prices as the last completed session's
  closing price, not the live market price.
"""

async def build_agent():

    # 1. Initialize MultiServerMCPClient.
    #    Point it to our market_analytics server.
    client = MultiServerMCPClient({
    "market_analytics": {
        "command": sys.executable,
        "args": [
            "-m",
            "algoninja.mcp_servers.market_analytics",
        ],
        "transport": "stdio",
    }
})

    # 2. Discover tools using await client.get_tools().
    tools = await client.get_tools()


    # 3. Initialize ChatOpenAI with settings.openai_model.
    llm = ChatOpenAI(model=settings.openai_model)

    # 4. Create the agent using:
    #    model
    #    tools
    #    system_prompt
    agent = create_agent(
        model=llm,
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
    )

    # 5. Return the agent.

    return agent