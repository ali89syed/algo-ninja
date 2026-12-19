import asyncio
from pprint import pprint
from unittest.mock import AsyncMock, patch

from algoninja.workflows.state import create_initial_state
from algoninja.workflows.trading_workflow import (
    build_trading_workflow,
)


async def main():
    state = create_initial_state(["AAPL"])
    state["account_equity"] = 10_000.0

    mock_strategy_result = {
        "candidates": ["AAPL"],
        "strategy_results": [
            {
                "symbol": "AAPL",
                "strategy": "EMA 20/50 Momentum",
                "signal": "BUY",
                "close": 100.0,
                "atr": 2.0,
                "trend": "bullish",
                "bullish_crossover": True,
            }
        ],
        "status": "scan_complete",
    }

    mock_research_result = {
        "research_reports": {
            "AAPL": "Simulated research report for testing."
        },
        "status": "research_complete",
    }

    module = "algoninja.workflows.trading_workflow"

    with (
        patch(
            f"{module}.trading_strategy_node",
            new=AsyncMock(return_value=mock_strategy_result),
        ),
        patch(
            f"{module}.market_research_node",
            new=AsyncMock(return_value=mock_research_result),
        ),
    ):
        workflow = build_trading_workflow()
        result = await workflow.ainvoke(state)

    pprint(result)

    assert len(result["candidates"]) == 1
    assert len(result["research_reports"]) == 1
    assert len(result["trade_proposals"]) == 1
    assert result["trade_proposals"][0]["quantity"] == 25
    assert result["status"] == "proposals_ready"

    print("PASS: Positive workflow path")


if __name__ == "__main__":
    asyncio.run(main())