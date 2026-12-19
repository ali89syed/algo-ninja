"""Offline, reproducible demonstration using the existing deterministic strategy."""
from uuid import uuid4

from algoninja.execution.approval import check_approval
from algoninja.execution.trade_validator import normalize_proposal, validate_trade
from algoninja.storage import trade_journal as journal

DEMO_ACCOUNT = {"paper": True, "status":"ACTIVE","trading_blocked":False,
                "account_blocked":False,"equity":100000.0,"last_equity":100000.0,
                "cash":100000.0,"buying_power":100000.0}

def replay_scan():
    import pandas as pd

    from algoninja.strategies.ema_momentum import build_trade_proposal, evaluate_strategy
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
    result.update(symbol="AAPL", last_session="synthetic-session", timeframe="1Day", bar_count=end)
    proposal = build_trade_proposal("AAPL", result, DEMO_ACCOUNT["equity"])
    if proposal is None:
        raise RuntimeError("Synthetic strategy produced no proposal")
    proposal = normalize_proposal(proposal, DEMO_ACCOUNT)
    proposal.update(mode="replay", last_session="synthetic-session", replay_id=uuid4().hex)
    return {"status":"proposals_ready","strategy_results":[result],"candidates":["AAPL"],
            "trade_proposals":[proposal], "research_reports":{"AAPL":
                "SIMULATED research placeholder. Live market research was not called."}, "errors":[]}

def simulate_trade(proposal, approval, path=journal.DEFAULT_PATH):
    if proposal.get("mode") != "replay" or not check_approval(proposal,approval):
        raise ValueError("Replay approval required")
    checked = validate_trade(proposal, DEMO_ACCOUNT, [], [])
    if not checked["valid"]:
        raise ValueError("; ".join(checked["errors"]))
    cid = "replay-" + proposal["replay_id"]
    if not journal.claim(cid,"replay",proposal,path):
        return {"status":"already_recorded", "client_order_id":cid}
    details = {"status":"simulated_accepted","client_order_id":cid,
               "message":"Simulation only. No broker request or fill."}
    journal.update(cid,"simulated_accepted",details,path)
    return details
