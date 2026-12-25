"""The LangGraph workflow that connects the nodes.

    scan (live):   strategy -> research -> proposal -> risk_gate -> human_approval -> execution
    scan (replay): replay_strategy ----------> proposal -> risk_gate -> human_approval -> execution
    research:      research
    review:        performance

human_approval and execution pause with interrupt(), so a graph that can reach them must be
compiled with a checkpointer (see workflows/runner.py). Research and review never pause.
"""

from langgraph.graph import END, START, StateGraph

from algoninja.workflows.demo_mvp import replay_strategy_node
from algoninja.workflows.gated_nodes import (
    execution_node,
    human_approval_node,
    performance_node,
    risk_gate_node,
)
from algoninja.workflows.nodes import (
    market_research_node,
    trade_proposal_node,
    trading_strategy_node,
)
from algoninja.workflows.state import TradingState


def route_entry(state: TradingState) -> str:
    """Choose the first node based on the requested mode."""

    # If mode is scan, return "strategy" ("replay_strategy" in replay).
    # If mode is research, return "research"; if review, "performance".
    # Otherwise, return END.
    if state["mode"] == "scan":
        return "replay_strategy" if state.get("run_mode") == "replay" else "strategy"
    elif state["mode"] == "research":
        return "research"
    elif state["mode"] == "review":
        return "performance"
    else:
        return END



def route_after_strategy(state: TradingState) -> str:
    """Determine whether research is necessary."""

    # If candidates is not empty, return "research".
    # Otherwise, return END.
    if state["candidates"]:
        return "research"
    else:
        return END


def route_after_research(state: TradingState) -> str:
    """Determine whether to construct trade proposals."""

    # If mode is scan AND candidates is not empty,
    # return "proposal".
    # Otherwise, return END.
    if state["mode"] == "scan" and state["candidates"]:
        return "proposal"
    else:
        return END


def route_after_proposal(state: TradingState) -> str:
    """Every proposal goes through the risk gate; no proposals means nothing to gate."""
    return "risk_gate" if state["trade_proposals"] else END


def route_after_risk_gate(state: TradingState) -> str:
    """Only proposals that passed the deterministic checks are shown for approval."""
    return "human_approval" if state["trade_proposals"] else END


def route_after_approval(state: TradingState) -> str:
    """Execution is reachable only with a recorded human approval."""
    return "execution" if state.get("approval") else END


def build_trading_workflow(checkpointer=None):
    """Construct and compile the AlgoNinja workflow."""

    # 1. Initialize StateGraph(TradingState).
    graph = StateGraph(TradingState)

    # 2. Register the nodes.
    graph.add_node("strategy", trading_strategy_node)
    graph.add_node("replay_strategy", replay_strategy_node)
    graph.add_node("research", market_research_node)
    graph.add_node("proposal", trade_proposal_node)
    graph.add_node("risk_gate", risk_gate_node)
    graph.add_node("human_approval", human_approval_node)
    graph.add_node("execution", execution_node)
    graph.add_node("performance", performance_node)

    # 3. Add conditional edges.
    graph.add_conditional_edges(
        START,
        route_entry,
        {
            "strategy": "strategy",
            "replay_strategy": "replay_strategy",
            "research": "research",
            "performance": "performance",
            END: END
        }
    )
    graph.add_conditional_edges(
        "strategy",
        route_after_strategy,
        {
            "research": "research",
            END: END
        }
    )
    # Replay has a placeholder research report, so it goes straight to the proposal.
    graph.add_conditional_edges(
        "replay_strategy",
        route_after_research,
        {
            "proposal": "proposal",
            END: END
        }
    )
    graph.add_conditional_edges(
        "research",
        route_after_research,
        {
            "proposal": "proposal",
            END: END
        }
    )
    graph.add_conditional_edges("proposal", route_after_proposal,
                                {"risk_gate": "risk_gate", END: END})
    graph.add_conditional_edges("risk_gate", route_after_risk_gate,
                                {"human_approval": "human_approval", END: END})
    graph.add_conditional_edges("human_approval", route_after_approval,
                                {"execution": "execution", END: END})

    # 4. Add regular edges to END.
    graph.add_edge("execution", END)
    graph.add_edge("performance", END)

    # 5. Compile the graph. The checkpointer saves each step, so a run paused for approval
    #    can be resumed later (after a Streamlit rerun, or a restart).
    return graph.compile(checkpointer=checkpointer)
