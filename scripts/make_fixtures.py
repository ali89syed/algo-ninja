"""Build the synthetic price bars used by tests and replay mode.

The prices are made up, so they can be shared freely and always give the same
result. The file ends on the exact day EMA20 crosses above EMA50.
    uv run python scripts/make_fixtures.py
"""

import math
from pathlib import Path

import pandas as pd

OUTPUT = Path(__file__).parents[1] / "data" / "fixtures" / "ema_crossover_bars.csv"
LAST_DATE = "2026-12-11"


def closing_price(day: int) -> float:
    """A slow decline, then a recovery, with a small daily wobble."""
    trend = 120 - 0.15 * day if day < 140 else 99 + 0.4 * (day - 140)
    return round(trend + math.sin(day / 3), 2)


def find_crossover_day(closes: pd.Series) -> int:
    fast = closes.ewm(span=20, adjust=False).mean()
    slow = closes.ewm(span=50, adjust=False).mean()
    for day in range(150, len(closes)):
        if fast[day - 1] <= slow[day - 1] and fast[day] > slow[day]:
            return day
    raise RuntimeError("The price path never crosses over")


def main() -> None:
    closes = pd.Series([closing_price(day) for day in range(300)])
    closes = closes[: find_crossover_day(closes) + 1]
    opens = closes.shift(1).fillna(closes.iloc[0])
    bars = pd.DataFrame(
        {
            "date": pd.bdate_range(end=LAST_DATE, periods=len(closes)).date,
            "open": opens,
            "high": (pd.concat([opens, closes], axis=1).max(axis=1) + 1).round(2),
            "low": (pd.concat([opens, closes], axis=1).min(axis=1) - 1).round(2),
            "close": closes,
            "volume": 1_000_000,
        }
    )
    bars.to_csv(OUTPUT, index=False)
    print(f"Wrote {len(bars)} bars to {OUTPUT}")


if __name__ == "__main__":
    main()
