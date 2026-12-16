import pandas as pd

from algoninja.tools.indicators import ema, atr

from algoninja.tools.signals import (
    crossover,
    crossunder,
    detect_trend,
)

from algoninja.tools.risk_management import (
    calculate_stop_loss,
    calculate_take_profit,
    calculate_position_size,
    calculate_risk_reward,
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