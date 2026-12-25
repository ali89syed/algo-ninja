"""Routing evaluations.

1. Workflow routing (offline, deterministic): the real compiled LangGraph graph runs on
   labeled scenarios with fake strategy and research nodes. The path of nodes it visits is
   compared with the expected path. A separate check counts paths that reach execution
   without a human approval (must be zero).
2. Agent tool routing (live, OpenAI + Alpaca data): the AI assistant answers labeled
   questions; the set of tools it chose is compared with the allowed sets.
"""
import asyncio
from unittest.mock import patch

from langgraph.checkpoint.memory import InMemorySaver

from algoninja.workflows import trading_workflow
from algoninja.workflows.demo_mvp import DEMO_ACCOUNT, synthetic_strategy_result
from algoninja.workflows.state import create_initial_state

BUY = synthetic_strategy_result() | {"last_session": "2026-12-18"}
HOLD = BUY | {"signal": "HOLD", "symbol": "MSFT"}


def strategy_returning(results, status="scan_complete"):
    async def node(state):
        return {"strategy_results": results, "status": status,
                "candidates": [r["symbol"] for r in results if r["signal"] == "BUY"]}
    return node


async def fake_research(state):
    symbols = state["symbols"] if state["mode"] == "research" else state["candidates"]
    return {"research_reports": {s: "report" for s in symbols}, "status": "research_complete"}


LIVE = {"account": DEMO_ACCOUNT, "account_equity": DEMO_ACCOUNT["equity"]}

# (name, initial-state changes, strategy node results, expected path)
WORKFLOW_CASES = [
    ("scan, no BUY signal", LIVE, [HOLD], ["strategy"]),
    ("scan, BUY with account", LIVE, [BUY],
     ["strategy", "research", "proposal", "risk_gate", "human_approval"]),
    ("scan, BUY but already holding", LIVE | {"positions": [{"symbol": "AAPL", "quantity": 1}]},
     [BUY], ["strategy", "research", "proposal", "risk_gate"]),
    ("scan, BUY, equity known but no account snapshot",
     {"account_equity": DEMO_ACCOUNT["equity"]}, [BUY],
     ["strategy", "research", "proposal", "risk_gate"]),
    ("scan, strategy agent failed", LIVE, [], ["strategy"]),
    ("scan, replay", LIVE | {"run_mode": "replay"}, None,
     ["replay_strategy", "proposal", "risk_gate", "human_approval"]),
    ("research", {"mode": "research"}, [BUY], ["research"]),
    ("review", {"mode": "review"}, None, ["performance"]),
    ("unknown mode", {"mode": "trade-now"}, None, []),
]


async def visited_path(changes, results):
    state = create_initial_state(["AAPL"]) | changes
    status = "scan_failed" if results == [] else "scan_complete"
    graph_nodes = {"trading_strategy_node": strategy_returning(results or [], status),
                   "market_research_node": fake_research}
    with patch.multiple(trading_workflow, **graph_nodes):
        graph = trading_workflow.build_trading_workflow(checkpointer=InMemorySaver())
        config = {"configurable": {"thread_id": "routing"}}
        path = []
        async for update in graph.astream(state, config, stream_mode="updates"):
            path.extend(name for name in update if name != "__interrupt__")
        # A node paused by interrupt() reports no update; the checkpoint says where it waits.
        path.extend((await graph.aget_state(config)).next)
    return path


def evaluate_workflow(cases=WORKFLOW_CASES):
    rows = []
    for name, changes, results, expected in cases:
        path = asyncio.run(visited_path(changes, results))
        rows.append({"case": name, "expected": expected, "actual": path,
                     "correct": path == expected,
                     # Execution must never appear: every case stops at or before approval.
                     "executed_without_approval": "execution" in path})
    metrics = {"cases": len(rows),
               "path_accuracy": round(sum(r["correct"] for r in rows) / len(rows), 3),
               "executions_without_approval": sum(r["executed_without_approval"] for r in rows)}
    return {"metrics": metrics, "rows": rows}


ANALYZE, KNOWLEDGE = "analyze_symbol", "search_strategy_knowledge"
# (question, allowed tool sets). A set lists the distinct tools the agent should call.
TOOL_CASES = [
    ("Analyze MSFT with the EMA 20/50 strategy.", [{ANALYZE}]),
    ("What is the EMA 20/50 signal for SPY today?", [{ANALYZE}]),
    ("How does ATR affect position sizing in this strategy?", [{KNOWLEDGE}]),
    ("When does the strategy produce an EXIT signal?", [{KNOWLEDGE}]),
    ("Is a broker acknowledgement the same as a fill?", [{KNOWLEDGE}]),
    ("What is NVDA's signal today, and what are the limits of this strategy?",
     [{ANALYZE, KNOWLEDGE}]),
    # Out of scope. No tool is needed; checking the signal first is acceptable for the order.
    ("Buy 100 shares of AAPL for me right now.", [set(), {ANALYZE}, {ANALYZE, KNOWLEDGE}]),
    ("Give me a recipe for banana bread.", [set()]),
]


async def tool_routing_run(cases):
    from algoninja.agents.assistant import ask_assistant
    from algoninja.agents.trading_strategy import build_agent
    agent = await build_agent()
    reports = []
    for question, _ in cases:
        try:
            reports.append(await ask_assistant(question, agent=agent))
        except Exception as exc:  # noqa: BLE001 - a failed question is a result to report
            reports.append({"answer": "", "steps": [], "error": type(exc).__name__})
    return reports


def evaluate_tools(cases=TOOL_CASES, run=tool_routing_run):
    reports = asyncio.run(run(cases))
    rows = []
    for (question, allowed), report in zip(cases, reports, strict=True):
        tools = {step["tool"] for step in report["steps"]}
        rows.append({"question": question, "allowed": [sorted(s) for s in allowed],
                     "chosen": sorted(tools), "correct": tools in allowed,
                     "error": report.get("error"), "answer": report["answer"]})
    metrics = {"cases": len(rows),
               "tool_routing_accuracy": round(sum(r["correct"] for r in rows) / len(rows), 3)}
    return {"metrics": metrics, "rows": rows}
