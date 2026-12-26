"""Start, resume and read checkpointed workflow runs. Used by the UI and the scripts.

A scan pauses twice for a person (approve, then submit). Between those steps the run lives
in a SQLite checkpoint file under data/runtime/, keyed by a thread id, so it survives
Streamlit reruns and restarts. Resuming is the only way to reach execution.

Each call opens the checkpointer for its own duration: Streamlit runs every call in a new
event loop (asyncio.run), and an async SQLite connection cannot be shared between loops.
"""
from pathlib import Path
from uuid import uuid4

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

from algoninja.failures import refuse_on_public_demo
from algoninja.workflows.state import create_initial_state
from algoninja.workflows.trading_workflow import build_trading_workflow

CHECKPOINT_PATH = Path("data/runtime/workflow_checkpoints.sqlite3")
JOURNAL_PATH = None  # None: the trade journal's default file
RECURSION_LIMIT = 25  # the longest path has eight steps; this is a safety bound


def _config(thread_id):
    return {"configurable": {"thread_id": thread_id, "journal_path": JOURNAL_PATH},
            "recursion_limit": RECURSION_LIMIT}


async def _run(thread_id, graph_input):
    """Run the graph until it ends or pauses, then return its saved state."""
    CHECKPOINT_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with AsyncSqliteSaver.from_conn_string(str(CHECKPOINT_PATH)) as saver:
        graph = build_trading_workflow(checkpointer=saver)
        config = _config(thread_id)
        if graph_input is not None:
            await graph.ainvoke(graph_input, config)
        snapshot = await graph.aget_state(config)
    pending = [item.value for item in snapshot.interrupts]
    return {"thread_id": thread_id, "values": snapshot.values,
            "pending": pending[0] if pending else None}


async def start_scan(symbols, run_mode, account, positions, open_orders):
    """Start a scan; it stops at the first human step (or at the end if nothing qualifies)."""
    if run_mode != "replay":
        refuse_on_public_demo()
    state = create_initial_state(list(symbols), mode="scan", run_mode=run_mode)
    state.update(account=account, account_equity=account["equity"] if account else None,
                 positions=list(positions), open_orders=list(open_orders))
    return await _run(uuid4().hex, state)


ACTIONS = {"approve": {"approve", "reject"}, "submit": {"submit", "cancel"}}


async def resume(thread_id, decision):
    """Answer the pending human step: approve/reject, then submit/cancel.

    Refuses when nothing is waiting (a finished run, a double click) or when the action does
    not belong to the step that is waiting, so a stale button can never skip a step.
    """
    current = await get_run(thread_id)
    pending = current["pending"]
    if pending is None:
        raise ValueError("This run is not waiting for a decision; scan again.")
    if decision.get("action") not in ACTIONS[pending["step"]]:
        raise ValueError(f"The run is waiting for the {pending['step']} step.")
    return await _run(thread_id, Command(resume=decision))


async def get_run(thread_id):
    """Read a run's saved state without running anything."""
    return await _run(thread_id, None)
