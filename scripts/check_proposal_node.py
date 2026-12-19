from pprint import pprint

from algoninja.workflows.state import create_initial_state
from algoninja.workflows.nodes import trade_proposal_node


state = create_initial_state(["AAPL"])

state["account_equity"] = 10_000.0
state["candidates"] = ["AAPL"]

state["strategy_results"] = [
    {
        "symbol": "AAPL",
        "strategy": "EMA 20/50 Momentum",
        "signal": "BUY",
        "close": 100.0,
        "atr": 2.0,
        "trend": "bullish",
        "bullish_crossover": True,
    }
]

result = trade_proposal_node(state)

pprint(result)

assert result["status"] == "proposals_ready"
assert len(result["trade_proposals"]) == 1

proposal = result["trade_proposals"][0]

assert proposal["quantity"] == 25
assert proposal["stop_loss"] == 96.0
assert proposal["take_profit"] == 108.0

print("PASS: Trade proposal node working")