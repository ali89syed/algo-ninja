"""The risk gate and human approval inside the LangGraph workflow (interrupts + checkpoints).

All offline: replay needs no services, and the live path uses fake strategy and research
nodes and a fake gateway. No test can reach the broker.
"""

import ast
import asyncio
from pathlib import Path
from unittest.mock import patch

import pytest

from algoninja.execution import approval as approval_module
from algoninja.storage import trade_journal as journal
from algoninja.workflows import gated_nodes, runner, trading_workflow
from algoninja.workflows.demo_mvp import DEMO_ACCOUNT, synthetic_strategy_result
from algoninja.workflows.state import create_initial_state

ROOT = Path(__file__).parent.parent


def run(coroutine):
    return asyncio.run(coroutine)


def start_replay(positions=(), orders=()):
    return run(runner.start_scan(["AAPL"], "replay", DEMO_ACCOUNT, positions, orders))


def approve_first(started):
    proposal_hash = started["pending"]["proposals"][0]["proposal_hash"]
    return run(runner.resume(started["thread_id"],
                             {"action": "approve", "proposal_hash": proposal_hash}))


# ---------- the happy path, step by step ----------

def test_replay_pauses_for_approval_then_for_submit_then_simulates():
    started = start_replay()
    assert started["values"]["status"] == "awaiting_approval"
    assert started["pending"]["step"] == "approve"
    assert journal.records() == []  # nothing happens before a person decides

    approved = approve_first(started)
    assert approved["values"]["status"] == "approved"
    assert approved["pending"]["step"] == "submit"
    assert journal.records() == []  # approval alone sends nothing

    done = run(runner.resume(started["thread_id"], {"action": "submit"}))
    assert done["values"]["status"] == "simulated"
    assert done["pending"] is None
    receipt = done["values"]["receipt"]
    assert receipt["status"] == "simulated_accepted"
    # The journal links the order to the recorded human approval.
    assert journal.get_approval(receipt["approval_id"]) is not None
    assert [row["mode"] for row in journal.records()] == ["replay"]


def test_a_paused_run_is_read_back_from_the_checkpoint():
    started = start_replay()
    again = run(runner.get_run(started["thread_id"]))  # a new connection, like a rerun
    assert again["pending"] == started["pending"]


# ---------- every way of not approving ----------

def test_reject_ends_the_run_without_an_order():
    started = start_replay()
    done = run(runner.resume(started["thread_id"], {"action": "reject"}))
    assert done["values"]["status"] == "rejected"
    assert done["pending"] is None
    assert journal.records() == []


def test_an_approval_for_a_different_proposal_is_refused():
    started = start_replay()
    done = run(runner.resume(started["thread_id"],
                             {"action": "approve", "proposal_hash": "0" * 64}))
    assert done["values"]["status"] == "rejected"
    assert done["values"]["approval"] is None
    assert journal.records() == []


def test_submit_cannot_skip_the_approval_step():
    started = start_replay()
    with pytest.raises(ValueError, match="approve step"):
        run(runner.resume(started["thread_id"], {"action": "submit"}))
    assert run(runner.get_run(started["thread_id"]))["pending"]["step"] == "approve"


def test_cancel_at_submit_sends_nothing():
    approved = approve_first(start_replay())
    done = run(runner.resume(approved["thread_id"], {"action": "cancel"}))
    assert done["values"]["status"] == "cancelled"
    assert journal.records() == []


def test_an_expired_approval_is_refused_at_submit(monkeypatch):
    approved = approve_first(start_replay())
    monkeypatch.setattr(approval_module, "APPROVAL_SECONDS", -1)  # already expired
    done = run(runner.resume(approved["thread_id"], {"action": "submit"}))
    assert done["values"]["status"] == "approval_expired"
    assert journal.records() == []


def test_a_finished_run_cannot_be_resumed_again():
    approved = approve_first(start_replay())
    run(runner.resume(approved["thread_id"], {"action": "submit"}))
    with pytest.raises(ValueError, match="not waiting"):
        run(runner.resume(approved["thread_id"], {"action": "submit"}))
    assert len(journal.records()) == 1


# ---------- the deterministic risk gate ----------

def test_the_risk_gate_refuses_a_symbol_already_held():
    started = start_replay(positions=[{"symbol": "AAPL", "quantity": 5}])
    assert started["pending"] is None  # nothing reaches the human
    values = started["values"]
    assert values["status"] == "risk_rejected"
    assert "Existing position in symbol" in values["rejected_proposals"][0]["errors"]


def test_the_risk_gate_fails_closed_without_an_account():
    state = create_initial_state(["AAPL"])
    state["trade_proposals"] = [{"symbol": "AAPL"}]
    result = gated_nodes.risk_gate_node(state)
    assert result["status"] == "risk_rejected"
    assert result["trade_proposals"] == []


def test_the_risk_gate_reduces_quantity_to_the_position_cap():
    account = DEMO_ACCOUNT | {"cash": 5000.0, "buying_power": 5000.0}
    started = run(runner.start_scan(["AAPL"], "replay", account, [], []))
    proposal = started["pending"]["proposals"][0]["proposal"]
    assert proposal["quantity"] * proposal["entry_price"] <= 5000.0


def test_the_risk_gate_needs_buy_evidence_for_each_proposal():
    state = create_initial_state(["AAPL"])
    state.update(account=DEMO_ACCOUNT, strategy_results=[{"symbol": "AAPL", "signal": "HOLD"}],
                 trade_proposals=[{"symbol": "AAPL", "entry_price": 100, "stop_loss": 96,
                                   "take_profit": 108, "quantity": 1}])
    result = gated_nodes.risk_gate_node(state)
    assert result["trade_proposals"] == []
    assert "BUY evidence" in result["rejected_proposals"][0]["errors"][0]


# ---------- the live path, with fakes ----------

def live_buy(state):
    result = synthetic_strategy_result() | {"last_session": "2026-12-18"}
    return {"strategy_results": [result], "candidates": ["AAPL"], "status": "scan_complete"}


async def fake_strategy(state):
    return live_buy(state)


async def fake_research(state):
    return {"research_reports": {"AAPL": "Report"}, "status": "research_complete"}


def test_live_orders_reach_the_gateway_only_after_both_human_steps():
    calls = []

    def fake_submit(proposal, approval, path):
        assert approval_module.check_approval(proposal, approval, path)  # a recorded approval
        calls.append(proposal)
        return {"broker_status": "accepted", "approval_id": approval["approval_id"]}

    with patch.object(trading_workflow, "trading_strategy_node", fake_strategy), \
         patch.object(trading_workflow, "market_research_node", fake_research), \
         patch.object(gated_nodes, "submit_paper_trade", fake_submit):
        started = run(runner.start_scan(["AAPL"], "live", DEMO_ACCOUNT, [], []))
        assert started["values"]["research_reports"] == {"AAPL": "Report"}
        approved = approve_first(started)
        assert calls == []
        done = run(runner.resume(started["thread_id"], {"action": "submit"}))

    assert [p["mode"] for p in calls] == ["live"]
    assert calls[0]["last_session"] == "2026-12-18"
    assert done["values"]["status"] == "submitted"
    assert approved["pending"]["run_mode"] == "live"


def test_a_gateway_refusal_is_reported_not_raised():
    def refusing(proposal, approval, path):
        raise ValueError("Regular market is closed; use demo replay")

    with patch.object(trading_workflow, "trading_strategy_node", fake_strategy), \
         patch.object(trading_workflow, "market_research_node", fake_research), \
         patch.object(gated_nodes, "submit_paper_trade", refusing):
        approved = approve_first(run(runner.start_scan(["AAPL"], "live", DEMO_ACCOUNT, [], [])))
        done = run(runner.resume(approved["thread_id"], {"action": "submit"}))
    assert done["values"]["status"] == "execution_refused"
    assert "market is closed" in done["values"]["errors"][-1]


# ---------- review mode ----------

def test_review_mode_routes_to_the_performance_analyst():
    graph = trading_workflow.build_trading_workflow()
    result = run(graph.ainvoke(create_initial_state([], mode="review")))
    assert result["status"] == "review_complete"
    assert result["performance_report"]["total_records"] == 0


# ---------- every entry point goes through the workflow ----------

GATED = {("algoninja.execution.approval", "approve"),
         ("algoninja.execution.gateway", "submit_paper_trade"),
         ("algoninja.workflows.demo_mvp", "simulate_trade")}


def imported_names(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {(node.module, alias.name) for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) for alias in node.names}


def test_only_the_workflow_can_approve_or_execute():
    """The UI, the scripts and every other module must go through the workflow's steps."""
    allowed = ROOT / "src" / "algoninja" / "workflows" / "gated_nodes.py"
    files = [*ROOT.glob("ui/*.py"), *ROOT.glob("scripts/*.py"), *ROOT.glob("evals/*.py"),
             *(ROOT / "src").rglob("*.py")]
    offenders = [f"{path.relative_to(ROOT)}: {name}" for path in files if path != allowed
                 for module, name in imported_names(path) & GATED]
    assert offenders == []
