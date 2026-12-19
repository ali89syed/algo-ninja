import asyncio
from pprint import pprint

from algoninja.workflows.nodes import trading_strategy_node
from algoninja.workflows.state import create_initial_state


async def main():
    state = create_initial_state(
        ["AAPL", "MSFT", "NVDA", "SPY", "QQQ"]
    )

    print("========== INITIAL STATE ==========")
    pprint(state)

    result = await trading_strategy_node(state)

    print("========== NODE OUTPUT ==========")
    pprint(result)

    print("========== CANDIDATES ==========")
    print(result["candidates"])

    print("========== UPDATED STATE ==========")
    state.update(result)
    pprint(state)


if __name__ == "__main__":
    asyncio.run(main())