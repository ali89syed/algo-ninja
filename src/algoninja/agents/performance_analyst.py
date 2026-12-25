"""Performance Analyst: deterministic review of the SQLite trade journal. No LLM.

It reports what the journal can prove and nothing more (BRD FR-13):
- order history by mode and status, and the planned risk of each trade;
- realized P&L only for live trades whose entry and exit fills were reconciled from Alpaca;
- "unavailable" when there are no such trades. Replay trades never fill, so they never
  count as closed.
Win rate, profit factor and expectancy are shown with a warning until there are enough
closed trades to say anything (MIN_SAMPLE). The demo makes no performance claims.
"""
import json
import math
from collections import Counter

MIN_SAMPLE = 20  # closed trades needed before the statistics mean anything
ATTENTION_STATUSES = {"pending", "unknown"}  # an order whose outcome is not yet known


def _number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _parse(row):
    """One journal row, with its JSON columns decoded. Bad JSON becomes an empty dict."""
    def load(text):
        try:
            value = json.loads(text or "{}")
        except (TypeError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}

    return {**row, "proposal": load(row.get("proposal")), "details": load(row.get("details"))}


def planned_trade(proposal):
    """Planned risk, reward and quantity from the approved proposal, or None if malformed."""
    entry, stop, target, quantity = (_number(proposal.get(key)) for key in
                                     ("entry_price", "stop_loss", "take_profit", "quantity"))
    if None in (entry, stop, target, quantity) or not (0 < stop < entry < target and quantity > 0):
        return None
    return {"risk": (entry - stop) * quantity, "reward": (target - entry) * quantity,
            "reward_risk": (target - entry) / (entry - stop)}


def closed_trade(row):
    """Entry and exit fills of a reconciled, fully closed live bracket order, or None.

    Closed means: the parent buy filled, and one bracket leg (target or stop) filled for the
    same quantity. Anything less (accepted, partly filled, still open) is not closed.
    """
    if row["mode"] != "live":
        return None
    details = row["details"]
    entry = _number(details.get("filled_avg_price"))
    quantity = _number(details.get("filled_qty"))
    if details.get("broker_status") != "filled" or not entry or not quantity:
        return None
    for leg in details.get("legs") or []:
        exit_price = _number(leg.get("filled_avg_price"))
        if leg.get("status") == "filled" and exit_price and _number(leg.get("filled_qty")) == quantity:
            return {"entry": entry, "exit": exit_price, "quantity": quantity,
                    "pnl": (exit_price - entry) * quantity}
    return None


def review_performance(rows, min_sample=MIN_SAMPLE):
    """Summarize journal rows (as returned by trade_journal.records()) into a report dict."""
    rows = [_parse(row) for row in rows]
    report = {
        "total_records": len(rows),
        "by_mode": dict(Counter(row["mode"] for row in rows)),
        "by_status": dict(Counter(row["status"] for row in rows)),
        "needs_reconciliation": sorted(row["client_id"] for row in rows
                                       if row["mode"] == "live"
                                       and row["status"] in ATTENTION_STATUSES),
        "planned": {},
        "closed_trades": [],
        "realized": None,
        "notes": [],
    }

    # Planned risk per mode, from the exact proposals that were approved.
    for mode in sorted(report["by_mode"]):
        plans = [plan for row in rows if row["mode"] == mode
                 if (plan := planned_trade(row["proposal"])) is not None]
        if plans:
            report["planned"][mode] = {
                "trades": len(plans),
                "total_planned_risk": round(sum(p["risk"] for p in plans), 2),
                "average_reward_risk": round(sum(p["reward_risk"] for p in plans) / len(plans), 2),
            }

    # Realized results, only from reconciled closed live trades.
    for row in rows:
        fill = closed_trade(row)
        plan = planned_trade(row["proposal"])
        if fill is None or plan is None:
            continue
        planned_risk_per_share = plan["risk"] / _number(row["proposal"]["quantity"])
        report["closed_trades"].append({
            "client_id": row["client_id"], "symbol": row["proposal"].get("symbol"),
            "entry": fill["entry"], "exit": fill["exit"], "quantity": fill["quantity"],
            "pnl": round(fill["pnl"], 2),
            # R multiple: profit or loss in units of the risk that was planned per share.
            "r_multiple": round((fill["exit"] - fill["entry"]) / planned_risk_per_share, 2),
        })

    closed = report["closed_trades"]
    if not closed:
        report["notes"].append("Realized P&L unavailable: no reconciled closed live trades. "
                               "Replay trades are simulated and never fill.")
        return report

    wins = [t["pnl"] for t in closed if t["pnl"] > 0]
    losses = [-t["pnl"] for t in closed if t["pnl"] < 0]
    report["realized"] = {
        "closed_count": len(closed),
        "total_pnl": round(sum(t["pnl"] for t in closed), 2),
        "win_rate": round(len(wins) / len(closed), 3),
        "profit_factor": round(sum(wins) / sum(losses), 2) if losses else None,
        "expectancy_r": round(sum(t["r_multiple"] for t in closed) / len(closed), 2),
    }
    if len(closed) < min_sample:
        report["notes"].append(f"Only {len(closed)} closed trade(s); at least {min_sample} are "
                               "needed before these statistics say anything about the strategy.")
    return report
