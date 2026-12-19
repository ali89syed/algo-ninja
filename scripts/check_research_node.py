import asyncio
from pprint import pprint

from algoninja.workflows.nodes import market_research_node
from algoninja.workflows.state import create_initial_state


async def main():
    print("========== TEST 1: NO CANDIDATES ==========")

    state = create_initial_state(["NVDA"])
    result = await market_research_node(state)

    pprint(result)

    assert result["status"] == "no_candidates"
    assert result["research_reports"] == {}

    print("PASS: Unnecessary research skipped")

    print("\n========== TEST 2: RESEARCH MODE ==========")

    state = create_initial_state(
        symbols=["NVDA"],
        mode="research",
    )

    result = await market_research_node(state)

    pprint(result)

    assert result["status"] == "research_complete"
    assert result["research_reports"].get("NVDA")

    print("PASS: Market research node working")


if __name__ == "__main__":
    asyncio.run(main())