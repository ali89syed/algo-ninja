"""Market Analytics MCP server: read-only analysis tools for the agents.

This server reads and calculates. It must never place, change or cancel orders.
It talks over stdio, so do not `print` here: stdout carries the MCP messages.
"""

from datetime import UTC, datetime

import pandas as pd
from alpaca.trading.client import TradingClient
from mcp.server.fastmcp import FastMCP

from algoninja.config import WATCHLIST, settings
from algoninja.failures import with_request_timeout
from algoninja.strategies.ema_momentum import evaluate_strategy
from algoninja.tools import market_data

mcp = FastMCP("Market Analytics")


def load_bars(symbol: str) -> pd.DataFrame:
    """Fetch validated, completed daily bars for one symbol from Alpaca."""
    trading_client = with_request_timeout(TradingClient(
        settings.alpaca_api_key.get_secret_value(),
        settings.alpaca_secret_key.get_secret_value(),
        paper=True,
    ))
    last_session = market_data.find_last_completed_session(trading_client, datetime.now(UTC))
    return market_data.fetch_daily_bars(
        market_data.make_data_client(settings), symbol, last_session
    )


@mcp.tool()
def analyze_symbol(symbol: str) -> dict:
    """Run the EMA 20/50 momentum strategy on one stock or ETF from the watchlist."""
    # The agent reads the docstring above to decide when to use this tool.

    # 1. Tidy the input: remove surrounding spaces and make it upper case.
    symbol = symbol.strip().upper()

    # 2. If the symbol is not in WATCHLIST, raise ValueError.
    #    A model chooses this input, so never trust it.
    if symbol not in WATCHLIST:
        raise ValueError(f"Symbol {symbol} is not in the watchlist.")

    # 3. Get the bars with load_bars().
    bars = load_bars(symbol)

    # 4. Run evaluate_strategy() on the bars.
    result = evaluate_strategy(bars)

    # 5. Return that result, with the "symbol" added to the dictionary.
    result["symbol"] = symbol
    result["timeframe"] = "1Day"
    result["last_session"] = bars.index[-1].isoformat()
    result["bar_count"] = len(bars)

    return result


if __name__ == "__main__":
    mcp.run()  # stdio is the default transport
