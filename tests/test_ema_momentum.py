"""What evaluate_strategy should return.

The result is a dictionary with these keys:
    strategy, signal, trend, close, ema_fast, ema_slow, atr,
    bullish_crossover, bearish_crossover

signal is "BUY", "EXIT", "HOLD" or "INSUFFICIENT_DATA".
"""

from pathlib import Path

import pytest

from algoninja.strategies.ema_momentum import evaluate_strategy
from algoninja.tools.market_data import load_bars_csv

# Synthetic bars that end on the exact day EMA20 crosses above EMA50.
FIXTURE = Path(__file__).parents[1] / "data" / "fixtures" / "ema_crossover_bars.csv"


@pytest.fixture
def bars():
    return load_bars_csv(FIXTURE)


def upside_down(bars):
    """Mirror the prices, which turns the bullish crossover into a bearish one."""
    mirrored = bars.copy()
    mirrored["close"] = 200 - bars["close"]
    mirrored["high"] = 200 - bars["low"]
    mirrored["low"] = 200 - bars["high"]
    return mirrored


def test_buy_on_bullish_crossover(bars):
    result = evaluate_strategy(bars)

    assert result["signal"] == "BUY"
    assert result["trend"] == "bullish"
    assert result["close"] == bars["close"].iloc[-1]
    assert result["ema_fast"] > result["ema_slow"]
    assert result["atr"] > 0


def test_exit_on_bearish_crossover(bars):
    result = evaluate_strategy(upside_down(bars))

    assert result["signal"] == "EXIT"
    assert result["trend"] == "bearish"


def test_hold_the_day_before_the_crossover(bars):
    # Dropping the last candle also proves the strategy cannot see the future.
    assert evaluate_strategy(bars.iloc[:-1])["signal"] == "HOLD"


def test_insufficient_data(bars):
    assert evaluate_strategy(bars.tail(50))["signal"] == "INSUFFICIENT_DATA"
