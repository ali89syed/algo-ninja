"""Shared state for the AlgoNinja trading workflow."""

from typing import Literal, TypedDict


class TradingState(TypedDict):
    mode: Literal["scan", "research", "review"]
    symbols: list[str]
    strategy_results: list[dict]
    candidates: list[str]
    research_reports: dict[str, str]
    trade_proposals: list[dict]
    errors: list[str]
    status: str
    account_equity: float | None


def create_initial_state(
    symbols: list[str],
    mode: Literal["scan", "research", "review"] = "scan",
) -> TradingState:
    """Create an empty workflow state for a new request."""

    # 1. Create a dictionary matching TradingState.
    state: TradingState = {
        "mode": mode,
        "symbols": symbols,
        "strategy_results": [],
        "candidates": [],
        "research_reports": {},
        "trade_proposals": [],
        "errors": [],
        "status": "pending",
        "account_equity": None
    }

    # 2. Populate symbols and mode from the function arguments.
    state["symbols"] = symbols
    state["mode"] = mode

    # 3. Initialize all result lists as empty lists.
    state["strategy_results"] = []
    state["candidates"] = []
    state["trade_proposals"] = []
    state["errors"] = []

    # 4. Initialize research_reports as an empty dictionary.
    state["research_reports"] = {}

    # 5. Set status to "pending".
    state["status"] = "pending"

    # 6. Return the dictionary.
    return state