import asyncio
from pprint import pprint
from unittest.mock import AsyncMock, patch

from langgraph.checkpoint.memory import InMemorySaver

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
                "last_session": "2026-12-18",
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
        # 1. No account snapshot: the risk gate fails closed.
        result = await build_trading_workflow().ainvoke(state)
        assert result["status"] == "risk_rejected", result["status"]
        assert result["trade_proposals"] == []
        print("PASS: risk gate refuses without an account snapshot")

        # 2. With an account: the proposal passes the gate and the run pauses for a person.
        account = {"paper": True, "status": "ACTIVE", "trading_blocked": False,
                   "account_blocked": False, "equity": 10_000.0, "last_equity": 10_000.0,
                   "cash": 10_000.0, "buying_power": 10_000.0}
        workflow = build_trading_workflow(checkpointer=InMemorySaver())
        config = {"configurable": {"thread_id": "check-positive"}}
        await workflow.ainvoke(state | {"account": account}, config)
        snapshot = await workflow.aget_state(config)

    pprint(snapshot.values["trade_proposals"])
    assert snapshot.values["status"] == "awaiting_approval"
    assert snapshot.next == ("human_approval",)
    proposals = snapshot.interrupts[0].value["proposals"]
    assert len(proposals) == 1
    assert proposals[0]["proposal"]["quantity"] == 10  # reduced to the 10% position cap

    print("PASS: Positive workflow path pauses for human approval")


if __name__ == "__main__":
    asyncio.run(main())
