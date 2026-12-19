import asyncio
from pprint import pprint

from algoninja.workflows.state import create_initial_state
from algoninja.workflows.trading_workflow import (
    build_trading_workflow,
)


async def main():
    print("========== BUILD WORKFLOW ==========")

    workflow = build_trading_workflow()

    print("PASS: Workflow compiled")

    print("\n========== GRAPH STRUCTURE ==========")

    print(workflow.get_graph().draw_mermaid())

    print("\n========== INITIAL STATE ==========")

    state = create_initial_state(
        ["AAPL", "MSFT", "NVDA", "SPY", "QQQ"]
    )

    # Simulated account equity for testing only.
    state["account_equity"] = 10_000.0

    pprint(state)

    print("\n========== EXECUTE WORKFLOW ==========")

    result = await workflow.ainvoke(state)

    print("\n========== FINAL STATE ==========")

    pprint(result)

    print("\n========== SUMMARY ==========")
    print("Status:", result["status"])
    print("Symbols scanned:", len(result["strategy_results"]))
    print("Candidates:", result["candidates"])
    print("Research reports:", len(result["research_reports"]))
    print("Trade proposals:", len(result["trade_proposals"]))
    print("Errors:", result["errors"])


if __name__ == "__main__":
    asyncio.run(main())