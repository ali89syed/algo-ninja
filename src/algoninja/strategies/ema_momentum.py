import math

import pandas as pd

from algoninja.tools.indicators import atr, ema
from algoninja.tools.risk_management import (
    calculate_position_size,
    calculate_risk_reward,
    calculate_stop_loss,
    calculate_take_profit,
)
from algoninja.tools.signals import (
    crossover,
    crossunder,
    detect_trend,
)


def evaluate_strategy(bars: pd.DataFrame) -> dict:
    """Evaluate the EMA 20/50 momentum strategy."""

    # 1. Check whether we have at least 51 candles.
    #    If not, return an insufficient-data result.
    if len(bars) < 51:
        return {
            "strategy": "EMA 20/50 Momentum",
            "signal": "INSUFFICIENT_DATA",
            "trend": "unknown",
            "close": None,
            "ema_fast": None,
            "ema_slow": None,
            "atr": None,
            "bullish_crossover": False,
            "bearish_crossover": False,
        }

    # 2. Extract closing prices.
    close_prices = bars["close"]

    # 3. Calculate EMA 20.
    ema_fast = ema(close_prices, period=20)

    # 4. Calculate EMA 50.
    ema_slow = ema(close_prices, period=50)

    # 5. Calculate ATR with period 14.
    atr_value = atr(bars, period=14)

    # 6. Detect bullish crossover using crossover().
    bullish_crossover = crossover(ema_fast, ema_slow)

    # 7. Detect bearish crossover using crossunder().
    bearish_crossover = crossunder(ema_fast, ema_slow)

    # 8. Determine current trend using detect_trend().
    trend = detect_trend(ema_fast, ema_slow)

    # 9. Determine the signal:
    #    Bullish crossover -> "BUY"
    #    Bearish crossover -> "EXIT"
    #    Otherwise         -> "HOLD"
    if bullish_crossover:
        signal = "BUY"
    elif bearish_crossover:
        signal = "EXIT"
    else:
        signal = "HOLD"

    # 10. Return a dictionary containing the results.
    return {
        "strategy": "EMA 20/50 Momentum",
        "signal": signal,
        "trend": trend,
        "close": close_prices.iloc[-1],
        "ema_fast": ema_fast.iloc[-1],
        "ema_slow": ema_slow.iloc[-1],
        "atr": atr_value.iloc[-1],
        "bullish_crossover": bullish_crossover,
        "bearish_crossover": bearish_crossover,
    }


def build_trade_proposal(
    symbol: str,
    strategy_result: dict,
    account_equity: float,
    risk_pct: float = 0.01,
    atr_multiplier: float = 2.0,
    reward_ratio: float = 2.0,
) -> dict | None:
    """Turn a BUY signal into a proposed trade. This does not place an order."""

    # 1. If the signal is not BUY, return None.
    if strategy_result["signal"] != "BUY":
        return None

    # 2. Extract entry price and ATR from strategy_result.
    entry_price = strategy_result["close"]
    atr_value = strategy_result["atr"]
    if (
        not math.isfinite(entry_price)
        or not math.isfinite(atr_value)
        or entry_price <= 0
        or atr_value <= 0
    ):
        return None

    # 3. Call calculate_stop_loss() with side="long".
    stop_loss = calculate_stop_loss(entry_price, atr_value, atr_multiplier, side="long")
    if not 0 < stop_loss < entry_price:
        return None
    # 4. Call calculate_take_profit().
    take_profit = calculate_take_profit(entry_price, stop_loss, reward_ratio, side="long")

    # 5. Call calculate_position_size().
    quantity = calculate_position_size(account_equity, risk_pct, entry_price, stop_loss)

    # 6. If quantity is zero, return None.
    if quantity <= 0:
        return None

    # 7. Call calculate_risk_reward().
    risk_reward = calculate_risk_reward(entry_price, stop_loss, take_profit)

    # 8. Return a dictionary containing:
    #    symbol, strategy, side, entry_price, stop_loss,
    #    take_profit, quantity, risk_reward
    return {
        "symbol": symbol,
        "strategy": strategy_result["strategy"],
        "side": "long",
        "entry_price": entry_price,
        "stop_loss": stop_loss,
        "take_profit": take_profit,
        "quantity": quantity,
        "risk_reward": risk_reward,
    }
