"""The gated end of the workflow: risk gate, human approval, execution, performance review.

These nodes are deterministic Python. No LLM can reach them with a decision of its own.
The two human steps pause the graph with interrupt(); the graph's checkpointer keeps the
paused run until the person answers, and the UI resumes it with Command(resume=...).

Decisions the UI sends back:
    approval step:  {"action": "approve", "proposal_hash": "<fingerprint>"} or {"action": "reject"}
    execution step: {"action": "submit"} or {"action": "cancel"}
"""
import asyncio
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt

from algoninja.agents.performance_analyst import review_performance
from algoninja.execution.approval import approve, check_approval, fingerprint
from algoninja.execution.gateway import submit_paper_trade
from algoninja.execution.trade_validator import normalize_proposal, validate_trade
from algoninja.failures import explain_failure
from algoninja.storage import trade_journal as journal
from algoninja.workflows.demo_mvp import simulate_trade
from algoninja.workflows.state import TradingState


def journal_path(config: RunnableConfig):
    """Tests and evaluations pass their own journal file; None means the default one."""
    return (config or {}).get("configurable", {}).get("journal_path")


def risk_gate_node(state: TradingState) -> dict:
    """Normalize every raw proposal and run the mandatory deterministic risk checks.

    Only proposals that pass reach the human. Fails closed: no account, no proposals.
    """
    account = state["account"]
    if not account:
        return {"trade_proposals": [], "status": "risk_rejected",
                "errors": [*state["errors"], "No paper account snapshot; risk gate refused."]}

    evidence = {result["symbol"]: result for result in state["strategy_results"]}
    passed, rejected = [], []
    for raw in state["trade_proposals"]:
        source = evidence.get(raw.get("symbol"), {})
        try:
            # The proposal must come from a fresh BUY on a known completed session.
            if source.get("signal") != "BUY" or not source.get("last_session"):
                raise ValueError("Missing BUY evidence or completed session")
            # Rounds prices and reduces quantity to the 1% risk and 10% position caps.
            proposal = normalize_proposal(raw, account)
        except (ValueError, KeyError, TypeError) as error:
            rejected.append({"proposal": raw, "errors": [f"Invalid proposal: {error}"]})
            continue
        proposal.update(mode=state["run_mode"], last_session=str(source["last_session"]))
        if state["run_mode"] == "replay":
            proposal["replay_id"] = uuid4().hex
        checked = validate_trade(proposal, account, state["positions"], state["open_orders"])
        if checked["valid"]:
            passed.append(proposal)
        else:
            rejected.append({"proposal": proposal, "errors": checked["errors"]})

    return {"trade_proposals": passed, "rejected_proposals": rejected,
            "status": "awaiting_approval" if passed else "risk_rejected"}


def human_approval_node(state: TradingState, config: RunnableConfig) -> dict:
    """Pause until a person approves one exact proposal (or rejects them all)."""
    proposals = state["trade_proposals"]
    decision = interrupt({
        "step": "approve",
        "proposals": [{"proposal_hash": fingerprint(p), "proposal": p} for p in proposals],
    })

    # Everything below runs only after the person answered.
    if not isinstance(decision, dict) or decision.get("action") != "approve":
        return {"status": "rejected", "approval": None}
    chosen = [p for p in proposals if fingerprint(p) == decision.get("proposal_hash")]
    if not chosen:
        return {"status": "rejected", "approval": None,
                "errors": [*state["errors"], "Approval did not match any proposal shown."]}
    proposal = chosen[0]
    return {"selected_proposal": proposal, "approval": approve(proposal, journal_path(config)),
            "status": "approved"}


async def execution_node(state: TradingState, config: RunnableConfig) -> dict:
    """Pause for the separate submit action, then simulate (replay) or submit (live).

    The gateway rechecks the approval, the account, the signal, market hours and the quote.
    """
    proposal, approval = state["selected_proposal"], state["approval"]
    decision = interrupt({"step": "submit", "proposal_hash": fingerprint(proposal),
                          "approved_at": approval["approved_at"], "run_mode": state["run_mode"]})

    if not isinstance(decision, dict) or decision.get("action") != "submit":
        return {"status": "cancelled"}
    path = journal_path(config)
    if not check_approval(proposal, approval, path):
        return {"status": "approval_expired",
                "errors": [*state["errors"], "Approval expired or invalid; scan again."]}
    try:
        if proposal["mode"] == "replay":
            receipt = simulate_trade(proposal, approval, path)
        else:
            # The gateway is synchronous and does network calls; keep the event loop free.
            receipt = await asyncio.to_thread(submit_paper_trade, proposal, approval, path)
    except ValueError as error:
        # Our own refusal messages (market closed, quote stale, signal gone) are safe to show.
        return {"status": "execution_refused", "errors": [*state["errors"], str(error)]}
    except Exception as error:  # an unexpected failure must not hide what happened
        return {"status": "execution_failed",
                "errors": [*state["errors"], "Execution failed: " + explain_failure(error)
                           + " Check the journal and the broker before retrying."]}
    return {"receipt": receipt,
            "status": "simulated" if proposal["mode"] == "replay" else "submitted"}


def performance_node(state: TradingState, config: RunnableConfig) -> dict:
    """Review mode: deterministic metrics from the journal."""
    try:
        rows = journal.records(journal_path(config))
    except Exception as error:
        return {"status": "review_failed",
                "errors": [*state["errors"], "Review failed: " + explain_failure(error)]}
    return {"performance_report": review_performance(rows), "status": "review_complete"}
