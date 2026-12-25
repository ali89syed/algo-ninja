"""Shared state for the AlgoNinja trading workflow."""

from typing import Literal, TypedDict


class TradingState(TypedDict):
    mode: Literal["scan", "research", "review"]
    run_mode: Literal["live", "replay"]  # replay never reaches the broker
    symbols: list[str]
    strategy_results: list[dict]
    candidates: list[str]
    research_reports: dict[str, str]
    trade_proposals: list[dict]  # after the risk gate: normalized and valid only
    rejected_proposals: list[dict]  # {"proposal", "errors"} for proposals the gate refused
    account: dict | None  # paper account snapshot used by the risk gate
    positions: list[dict]
    open_orders: list[dict]
    approval: dict | None  # recorded human approval of one exact proposal
    selected_proposal: dict | None  # the proposal the human approved
    receipt: dict | None  # broker or simulation result
    performance_report: dict | None  # review mode
    errors: list[str]
    status: str
    account_equity: float | None


def create_initial_state(
    symbols: list[str],
    mode: Literal["scan", "research", "review"] = "scan",
    run_mode: Literal["live", "replay"] = "live",
) -> TradingState:
    """Create an empty workflow state for a new request."""

    # 1. Create a dictionary matching TradingState.
    state: TradingState = {
        "mode": mode,
        "run_mode": run_mode,
        "symbols": symbols,
        "strategy_results": [],
        "candidates": [],
        "research_reports": {},
        "trade_proposals": [],
        "rejected_proposals": [],
        "account": None,
        "positions": [],
        "open_orders": [],
        "approval": None,
        "selected_proposal": None,
        "receipt": None,
        "performance_report": None,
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
