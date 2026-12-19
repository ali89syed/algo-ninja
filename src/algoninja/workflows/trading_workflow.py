"""The LangGraph workflow that connects the nodes."""

from langgraph.graph import END, START, StateGraph

from algoninja.workflows.nodes import (
    market_research_node,
    trade_proposal_node,
    trading_strategy_node,
)
from algoninja.workflows.state import TradingState


def route_entry(state: TradingState) -> str:
    """Choose the first node based on the requested mode."""

    # If mode is scan, return "strategy".
    # If mode is research, return "research".
    # Otherwise, return END.
    if state["mode"] == "scan":
        return "strategy"
    elif state["mode"] == "research":
        return "research"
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

def build_trading_workflow():
    """Construct and compile the AlgoNinja workflow."""

    # 1. Initialize StateGraph(TradingState).
    graph = StateGraph(TradingState)

    # 2. Register three nodes using add_node():
    #    "strategy" -> trading_strategy_node
    #    "research" -> market_research_node
    #    "proposal" -> trade_proposal_node
    graph.add_node("strategy", trading_strategy_node)
    graph.add_node("research", market_research_node)
    graph.add_node("proposal", trade_proposal_node)

    # 3. Add conditional edges using add_conditional_edges():
    #    START -> route_entry
    #    "strategy" -> route_after_strategy
    #    "research" -> route_after_research
    graph.add_conditional_edges(
        START,
        route_entry,
        {
            "strategy": "strategy",
            "research": "research",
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
    graph.add_conditional_edges(
        "research",
        route_after_research,
        {
            "proposal": "proposal",
            END: END
        }
    )

    # 4. Add a regular edge from "proposal" to END.
    graph.add_edge("proposal", END)

    # 5. Compile the graph using .compile().
    graph = graph.compile()

    # 6. Return the compiled graph.

    return graph