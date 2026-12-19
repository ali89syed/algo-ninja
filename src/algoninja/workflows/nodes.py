"""Workflow nodes: one small function per step of the trading workflow."""
import json

from langchain_core.messages import ToolMessage

from algoninja.agents.trading_strategy import build_agent
from algoninja.workflows.state import TradingState

from algoninja.agents.market_research import (
    build_market_research_agent,
)
from algoninja.strategies.ema_momentum import build_trade_proposal

def extract_strategy_results(messages: list) -> list[dict]:
    """Extract strategy results from MCP tool messages."""

    results = []

    for message in messages:
        if not isinstance(message, ToolMessage):
            continue

        if message.name != "analyze_symbol":
            continue

        if message.status == "error":
            continue

        content = message.content

        if isinstance(content, str):
            texts = [content]
        else:
            texts = [
                item["text"]
                for item in content
                if isinstance(item, dict)
                and item.get("type") == "text"
            ]

        for text in texts:
            try:
                result = json.loads(text)
            except json.JSONDecodeError:
                continue

            if (
                isinstance(result, dict)
                and "symbol" in result
                and "signal" in result
            ):
                results.append(result)

    return results


async def trading_strategy_node(state: TradingState) -> dict:
    """Scan requested symbols and identify trading candidates."""

    # 1. Extract symbols from state.
    symbols = state["symbols"]

    # 2. Build the agent using await build_agent().
    agent = await build_agent()

    # 3. Construct a prompt asking the agent to analyze
    #    all requested symbols using EMA 20/50.
    #    Hint: ", ".join(symbols)
    prompt = f"Analyze the following symbols using EMA 20/50: {', '.join(symbols)}"

    # 4. Invoke the agent using await agent.ainvoke().
    result = await agent.ainvoke({"messages": [{"role": "user", "content": prompt}]})

    # 5. Extract the actual strategy results using
    #    extract_strategy_results(result["messages"]).
    strategy_results = extract_strategy_results(result["messages"])

    # 6. Filter results to requested symbols.
    #    Collect unique symbols where signal == "BUY".
    candidates = sorted({
        item["symbol"]
        for item in strategy_results
        if item["signal"] == "BUY"
    })

    # 7. Identify any requested symbols with missing results.
    #    Compare with every symbol that came back (BUY, HOLD or EXIT), not just BUYs.
    analyzed_symbols = {item["symbol"] for item in strategy_results}
    missing_symbols = set(symbols) - analyzed_symbols

    # 8. Return a dictionary containing:
    #    strategy_results: extracted results
    #    candidates: list of BUY symbols
    #    errors: existing errors + any missing-result errors
    #    status: "scan_complete" or "scan_incomplete"
    errors = state["errors"] + [
        f"Missing result for symbol: {symbol}"
        for symbol in missing_symbols
    ]
    return {
        "strategy_results": strategy_results,
        "candidates": candidates,
        "errors": errors,
        "status": "scan_complete" if not missing_symbols else "scan_incomplete"
    }

async def market_research_node(state: TradingState) -> dict:
    """Research market catalysts for selected symbols."""

    # 1. Determine which symbols to research.
    #    research mode -> state["symbols"]
    #    scan mode     -> state["candidates"]
    symbols = state["symbols"] if state["mode"] == "research" else state["candidates"]

    # 2. If there are no symbols, return:
    #    research_reports: {}
    #    status: "no_candidates"
    if not symbols:
        return {
            "research_reports": {},
            "status": "no_candidates"
        }

    # 3. Build the Market Research Agent.
    #    Remember: build_market_research_agent()
    #    is a synchronous function.
    agent = build_market_research_agent()

    # 4. Initialize an empty reports dictionary.
    #    Copy the existing errors list.
    research_reports = {}
    errors = state["errors"][:]

    # 5. Loop through the selected symbols.
    for symbol in symbols:
        # a. Construct a research question.
        question = f"What are the recent market catalysts for {symbol}?"

        try:
            # b. Call await agent.ainvoke().
            result = await agent.ainvoke({"messages": [{"role": "user", "content": question}]})

            # c. Extract the final message content.
            content = result["messages"][-1].content

            # d. Store the report using the symbol as the key.
            research_reports[symbol] = content

        except Exception as e:
            # Handle failures individually and record errors.
            errors.append(f"Error researching {symbol}: {str(e)}")

    # 6. Return updated fields:
    #    research_reports
    #    errors
    #    status: "research_complete" or "research_incomplete"
    return {
        "research_reports": research_reports,
        "errors": errors,
        "status": "research_complete" if len(errors) == len(state["errors"]) else "research_incomplete"
    }

def trade_proposal_node(state: TradingState) -> dict:
    """Build trade proposals for qualified BUY candidates."""

    # 1. If mode is not "scan", return no proposals.
    if state["mode"] != "scan":
        return {
            "trade_proposals": [],
            "status": "no_proposals"
        }

    # 2. If candidates is empty, return no proposals
    #    with status "no_candidates".
    if not state["candidates"]:
        return {
            "trade_proposals": [],
            "status": "no_candidates"
        }

    # 3. Retrieve account_equity.
    #    If missing or invalid, return no proposals
    #    and record an error.
    account_equity = state["account_equity"]
    if account_equity is None or account_equity <= 0:
        return {
            "trade_proposals": [],
            "status": "no_proposals"
        }

    # 4. Initialize an empty proposals list.
    proposals = []

    # 5. Loop through state["strategy_results"].
    for strategy_result in state["strategy_results"]:
        symbol = strategy_result.get("symbol")
        signal = strategy_result.get("signal")

        # 6. Check whether the result's symbol is in candidates
        #    and the signal is BUY.
        if symbol in state["candidates"] and signal == "BUY":
            # 7. Call build_trade_proposal() using:
            #    symbol
            #    strategy_result
            #    account_equity
            proposal = build_trade_proposal(symbol, strategy_result, account_equity)

            # 8. If the proposal is not None, append it.
            #    Avoid duplicate proposals for the same symbol.
            if proposal and all(p["symbol"] != symbol for p in proposals):
                proposals.append(proposal)

    # 6. Check whether the result's symbol is in candidates
    #    and the signal is BUY.
        if symbol in state["candidates"] and signal == "BUY":
            # 7. Call build_trade_proposal() using:
            #    symbol
            #    strategy_result
            #    account_equity
            proposal = build_trade_proposal(symbol, strategy_result, account_equity)

            # 8. If the proposal is not None, append it.
            #    Avoid duplicate proposals for the same symbol.
            if proposal and all(p["symbol"] != symbol for p in proposals):
                proposals.append(proposal)
    # 9. Return:
    #    trade_proposals: proposals
    #    status: "proposals_ready" or "no_proposals"
    return {
        "trade_proposals": proposals,
        "status": "proposals_ready" if proposals else "no_proposals"
    }
