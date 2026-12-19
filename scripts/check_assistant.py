"""Ask the AI assistant one live question (uses OpenAI and Alpaca market data, read-only).

uv run python scripts/check_assistant.py
"""

import asyncio
from pprint import pprint

from algoninja.agents.assistant import ask_assistant, tracing_status

QUESTION = (
    "What is AAPL's EMA 20/50 signal, and how does ATR affect the risk sizing "
    "of a trade based on it?"
)


async def main() -> None:
    print("LangSmith tracing:", tracing_status())
    report = await ask_assistant(QUESTION)

    for step in report["steps"]:
        print(f"\n--- Tool call: {step['tool']}")
        print("args:", step["args"])
        if step["error"]:
            print("ERROR:", step["error"])
        for source in step["sources"]:
            print("retrieved note:", source["source"], "score", source["score"])
        if step["tool"] == "analyze_symbol":
            pprint(step["result"])

    print("\n=== ANSWER ===")
    print(report["answer"])

    tools_used = {step["tool"] for step in report["steps"]}
    assert "analyze_symbol" in tools_used, "Expected the agent to use the MCP tool"
    assert "search_strategy_knowledge" in tools_used, "Expected the agent to search the notes"
    print("\nPASS: the agent chose both the MCP tool and the knowledge search")


if __name__ == "__main__":
    asyncio.run(main())
