"""Performance Analyst: deterministic metrics from journal rows, and the fills it relies on."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from algoninja.agents.performance_analyst import review_performance
from algoninja.execution.gateway import _order_details

PROPOSAL = {"symbol": "AAPL", "entry_price": 100.0, "stop_loss": 96.0, "take_profit": 108.0,
            "quantity": 10}  # planned risk: 4 per share, 40 in total


def row(client_id, mode="live", status="filled", details=None, proposal=PROPOSAL):
    return {"client_id": client_id, "mode": mode, "status": status,
            "created_at": "2026-12-21T15:00:00+00:00", "proposal": json.dumps(proposal),
            "details": json.dumps(details or {})}


def closed(client_id, exit_price, leg_qty="10"):
    return row(client_id, details={
        "broker_status": "filled", "filled_qty": "10", "filled_avg_price": 100.0,
        "legs": [{"order_type": "limit", "status": "filled", "filled_qty": leg_qty,
                  "filled_avg_price": exit_price},
                 {"order_type": "stop", "status": "canceled", "filled_qty": "0",
                  "filled_avg_price": None}]})


def test_an_empty_journal_reports_pnl_as_unavailable():
    report = review_performance([])
    assert report["total_records"] == 0
    assert report["realized"] is None
    assert "unavailable" in report["notes"][0]


def test_replay_trades_have_planned_risk_but_never_realized_pnl():
    report = review_performance([row("r1", mode="replay", status="simulated_accepted")])
    assert report["planned"]["replay"] == {"trades": 1, "total_planned_risk": 40.0,
                                           "average_reward_risk": 2.0}
    assert report["realized"] is None
    assert report["closed_trades"] == []


def test_accepted_or_unknown_orders_are_not_closed_and_unknown_needs_reconciliation():
    rows = [row("a1", status="accepted", details={"broker_status": "accepted"}),
            row("u1", status="unknown", details={"message": "uncertain"})]
    report = review_performance(rows)
    assert report["realized"] is None
    assert report["needs_reconciliation"] == ["u1"]
    assert report["by_status"] == {"accepted": 1, "unknown": 1}


def test_closed_trades_give_pnl_r_multiples_and_statistics_with_a_sample_warning():
    report = review_performance([closed("w1", 108.0), closed("l1", 96.0)])
    trades = {t["client_id"]: t for t in report["closed_trades"]}
    assert trades["w1"]["pnl"] == 80.0 and trades["w1"]["r_multiple"] == 2.0
    assert trades["l1"]["pnl"] == -40.0 and trades["l1"]["r_multiple"] == -1.0
    assert report["realized"] == {"closed_count": 2, "total_pnl": 40.0, "win_rate": 0.5,
                                  "profit_factor": 2.0, "expectancy_r": 0.5}
    assert "at least 20" in report["notes"][0]  # no claims from two trades


def test_a_partly_filled_exit_is_not_a_closed_trade():
    report = review_performance([closed("p1", 108.0, leg_qty="4")])
    assert report["closed_trades"] == []


def test_malformed_rows_do_not_crash_the_review():
    bad = {"client_id": "x", "mode": "live", "status": "filled", "proposal": "not json",
           "details": "[1, 2]"}
    report = review_performance([bad])
    assert report["total_records"] == 1
    assert report["planned"] == {}


def test_order_details_keep_fill_prices_of_the_parent_and_its_legs():
    leg = SimpleNamespace(order_type=SimpleNamespace(value="limit"),
                          status=SimpleNamespace(value="filled"), filled_qty="10",
                          filled_avg_price="108.25")
    order = SimpleNamespace(id="o1", status=SimpleNamespace(value="filled"), filled_qty="10",
                            client_order_id="an-1", filled_avg_price="100.5", legs=[leg])
    details = _order_details(order)
    assert details["filled_avg_price"] == 100.5
    assert details["legs"] == [{"order_type": "limit", "status": "filled", "filled_qty": "10",
                                "filled_avg_price": 108.25}]


def test_order_details_never_invent_a_price():
    order = MagicMock(id="o1", filled_qty="0", client_order_id="an-1")
    order.status.value = "accepted"
    details = _order_details(order)  # a mock "price" is not a price
    assert details["filled_avg_price"] is None
    assert details["legs"] == []
