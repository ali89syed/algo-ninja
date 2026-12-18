"""Ask the Market Research Agent for a live report (uses OpenAI and Tavily).

uv run python scripts/check_market_research.py
"""

from algoninja.agents.market_research import build_agent

QUESTION = """
Research recent news for AAPL, MSFT and NVDA.
Rank them by how much a closer look is justified, and cite your sources.
If the news is thin or a search fails, say so honestly.
"""


def main() -> None:
    agent = build_agent()
    print("PASS: Agent initialized\n")

    result = agent.invoke({"messages": [{"role": "user", "content": QUESTION}]})

    for message in result["messages"]:
        message.pretty_print()


if __name__ == "__main__":
    main()
