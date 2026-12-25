"""Offline, reproducible demonstration using the existing deterministic strategy.

Replay runs through the same LangGraph workflow as live trading (risk gate, human approval,
execution), but its strategy step uses synthetic candles and its execution step only
simulates. It never reaches the broker.
"""
import json

from algoninja.execution.approval import check_approval
from algoninja.execution.trade_validator import validate_trade
from algoninja.storage import trade_journal as journal

DEMO_ACCOUNT = {"paper": True, "status":"ACTIVE","trading_blocked":False,
                "account_blocked":False,"equity":100000.0,"last_equity":100000.0,
                "cash":100000.0,"buying_power":100000.0}
REPLAY_SESSION = "synthetic-session"
REPLAY_RESEARCH = "SIMULATED research placeholder. Live market research was not called."


def synthetic_strategy_result():
    """Evaluate the real EMA strategy on synthetic candles that contain one fresh crossover."""
    import pandas as pd

    from algoninja.strategies.ema_momentum import evaluate_strategy
    closes = [110-i*.08 for i in range(180)] + [95.6+i*.5 for i in range(1,100)]
    bars = pd.DataFrame({"open":closes,"close":closes,
                         "high":[c+1 for c in closes],"low":[c-1 for c in closes],
                         "volume":[100000 for _ in closes]})
    for end in range(181,len(bars)+1):
        result = evaluate_strategy(bars.iloc[:end])
        if result["signal"] == "BUY":
            break
    else:
        raise RuntimeError("Synthetic crossover fixture failed")
    result.update(symbol="AAPL", last_session=REPLAY_SESSION, timeframe="1Day", bar_count=end)
    # Plain Python types only (pandas returns numpy numbers), so the checkpointer can save it.
    return json.loads(json.dumps(result, default=lambda value: value.item()))


def replay_strategy_node(state):
    """Workflow node used in replay instead of the strategy agent. No API or LLM calls."""
    result = synthetic_strategy_result()
    return {"strategy_results": [result], "candidates": [result["symbol"]],
            "research_reports": {result["symbol"]: REPLAY_RESEARCH},
            "status": "scan_complete"}


def simulate_trade(proposal, approval, path=None):
    if proposal.get("mode") != "replay" or not check_approval(proposal, approval, path):
        raise ValueError("Replay approval required")
    checked = validate_trade(proposal, DEMO_ACCOUNT, [], [])
    if not checked["valid"]:
        raise ValueError("; ".join(checked["errors"]))
    cid = "replay-" + proposal["replay_id"]
    if not journal.claim(cid,"replay",proposal,path):
        return {"status":"already_recorded", "client_order_id":cid}
    details = {"status":"simulated_accepted","client_order_id":cid,
               "approval_id":approval["approval_id"],
               "message":"Simulation only. No broker request or fill."}
    journal.update(cid,"simulated_accepted",details,path)
    return details
