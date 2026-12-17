"""What evaluate_strategy should return.

The result is a dictionary with these keys:
    strategy, signal, trend, close, ema_fast, ema_slow, atr,
    bullish_crossover, bearish_crossover

signal is "BUY", "EXIT", "HOLD" or "INSUFFICIENT_DATA".
"""

from pathlib import Path

import pytest

from algoninja.strategies.ema_momentum import build_trade_proposal, evaluate_strategy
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


BUY_RESULT = {"strategy": "EMA 20/50 Momentum", "signal": "BUY", "close": 100.0, "atr": 2.0}


def test_valid_trade_proposal():
    # Stop = 100 - 2 * 2 = 96. Target = 100 + 2 * 4 = 108. 1% of $10,000 / $4 = 25 shares.
    proposal = build_trade_proposal("AAPL", BUY_RESULT, account_equity=10_000)

    assert proposal == {
        "symbol": "AAPL",
        "strategy": "EMA 20/50 Momentum",
        "side": "long",
        "entry_price": 100.0,
        "stop_loss": 96.0,
        "take_profit": 108.0,
        "quantity": 25,
        "risk_reward": 2.0,
    }


def test_hold_returns_no_proposal():
    assert build_trade_proposal("AAPL", {"signal": "HOLD"}, 10_000) is None


def test_exit_returns_no_new_long_proposal():
    assert build_trade_proposal("AAPL", {"signal": "EXIT"}, 10_000) is None


def test_no_proposal_when_one_share_risks_too_much():
    # 1% of $100 is $1, but one share risks $4.
    assert build_trade_proposal("AAPL", BUY_RESULT, account_equity=100) is None


import pytest


@pytest.mark.parametrize(
    "close, atr_value",
    [
        (0, 2),
        (-100, 2),
        (100, 0),
        (100, -2),
        (float("nan"), 2),
        (100, float("inf")),
        (10, 6),
    ],
)
def test_invalid_trade_proposal(close, atr_value):
    result = {
        "strategy": "EMA 20/50 Momentum",
        "signal": "BUY",
        "close": close,
        "atr": atr_value,
    }

    assert build_trade_proposal("AAPL", result, 10_000) is None
