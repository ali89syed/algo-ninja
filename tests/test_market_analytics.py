"""The MCP tool, tested with saved bars instead of Alpaca."""

from pathlib import Path

import pytest

from algoninja.mcp_servers import market_analytics
from algoninja.tools.market_data import load_bars_csv

FIXTURE = Path(__file__).parents[1] / "data" / "fixtures" / "ema_crossover_bars.csv"


@pytest.fixture(autouse=True)
def use_saved_bars(monkeypatch):
    """Swap the Alpaca download for the fixture file."""
    monkeypatch.setattr(market_analytics, "load_bars", lambda symbol: load_bars_csv(FIXTURE))


def test_analyze_symbol():
    result = market_analytics.analyze_symbol(" aapl ")

    assert result["symbol"] == "AAPL"
    assert result["signal"] == "BUY"


def test_symbol_outside_the_watchlist_is_rejected():
    with pytest.raises(ValueError):
        market_analytics.analyze_symbol("DOGE")
