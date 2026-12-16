"""Technical indicators used by the strategies.

An indicator turns price history into a number for every day.

EMA (exponential moving average): an average of closing prices that gives recent
days more weight, so it reacts faster than a plain average.

ATR (average true range): how far a price typically moves in a day. We use it to
place the stop loss: a jumpy stock gets a wider stop than a calm one.
"""

import pandas as pd  # type: ignore[reportMissingModuleSource]


def ema(values: pd.Series, period: int) -> pd.Series:
    """Return the exponential moving average of `values`, one result per input."""
    # 1. A pandas Series has a method called `ewm` (exponentially weighted).
    #    Give it `span=period` and `adjust=False`.
    # 2. Ask that object for its mean, and return it.
    return values.ewm(span=period, adjust=False).mean()


def atr(bars: pd.DataFrame, period: int = 14) -> pd.Series:
    """Return the average true range. `bars` has high, low and close columns."""
    #     # 1. Get the previous candle's closing price
    previous_close = bars["close"].shift(1)

    # 2. Calculate the three possible ranges
    high_low = bars["high"] - bars["low"]
    high_close = (bars["high"] - previous_close).abs()
    low_close = (bars["low"] - previous_close).abs()

    # 3. Select the maximum range for each candle
    true_range = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)

    # 4. Smooth the true range
    result = true_range.ewm(alpha=1 / period, adjust=False).mean()
    return result


def sma(values: pd.Series, period: int) -> pd.Series:
    """Return the simple moving average."""
    return values.rolling(window=period).mean()


def rsi(values: pd.Series, period: int = 14) -> pd.Series:
    """Return the relative strength index."""

    # 1. Calculate price changes
    delta = values.diff()

    # 2. Separate gains and losses
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)

    # 3. Smooth gains and losses
    avg_gain = gains.ewm(alpha=1 / period, adjust=False).mean()
    avg_loss = losses.ewm(alpha=1 / period, adjust=False).mean()

    # 4. Calculate relative strength
    rs = avg_gain / avg_loss

    # 5. Calculate RSI
    rsi = 100 - (100 / (1 + rs))

    # 6. Handle zero gains and losses
    rsi = rsi.mask((avg_loss == 0) & (avg_gain > 0), 100)
    rsi = rsi.mask((avg_gain == 0) & (avg_loss > 0), 0)
    rsi = rsi.mask((avg_gain == 0) & (avg_loss == 0), 50)

    return rsi


def relative_volume(volume: pd.Series, period: int = 20) -> pd.Series:
    """Compare current volume with average historical volume."""

    # 1. Calculate average volume excluding current candle
    avg_volume = volume.shift(1).rolling(window=period).mean()

    # 2. Divide current volume by average volume
    relative_vol = volume / avg_volume

    # 3. Handle zero average volume
    relative_vol = relative_vol.mask(avg_volume == 0, 0)

    # 4. Return the resulting Series
    return relative_vol


if __name__ == "__main__":
    # TESTING
    print("Testing EMA:")
    test_values = pd.Series([1, 2, 3, 4, 5])
    print(ema(test_values, period=3))
    print("=" * 60)
    print("Testing ATR:")
    test_bars = pd.DataFrame(
        {"high": [10, 12, 11, 13, 14], "low": [8, 9, 10, 11, 12], "close": [9, 11, 10, 12, 13]}
    )
    print(atr(test_bars, period=3))
    print("=" * 60)
    print("Testing SMA:")
    print(sma(test_values, period=3))
    print("=" * 60)
    print("Testing RSI:")
    print(rsi(test_values, period=3))
    print("=" * 60)
    print("Testing Relative Volume:")
    test_volume = pd.Series([100, 200, 150, 300, 250])
    print(relative_volume(test_volume, period=3))
