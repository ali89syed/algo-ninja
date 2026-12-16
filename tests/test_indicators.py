"""Small examples you can check with a calculator."""

import pandas as pd

from algoninja.tools.indicators import atr, ema


def test_ema_weights_recent_values_more():
    # span=3 means each new value counts for half: new = 0.5 * value + 0.5 * previous
    #   day 1: 2
    #   day 2: 0.5 * 4 + 0.5 * 2 = 3
    #   day 3: 0.5 * 8 + 0.5 * 3 = 5.5
    result = ema(pd.Series([2.0, 4.0, 8.0]), period=3)

    assert result.tolist() == [2.0, 3.0, 5.5]


def test_atr_includes_overnight_gaps():
    bars = pd.DataFrame(
        {"high": [10.0, 12.0, 11.0], "low": [8.0, 11.0, 7.0], "close": [9, 11.5, 8]}
    )
    # True range per day:
    #   day 1: 10 - 8 = 2 (there is no yesterday yet)
    #   day 2: largest of 1, |12 - 9| = 3, |11 - 9| = 2        -> 3
    #   day 3: largest of 4, |11 - 11.5| = 0.5, |7 - 11.5| = 4.5 -> 4.5
    # With period=2 the smoothing again counts each new value for half.
    result = atr(bars, period=2)

    assert result.tolist() == [2.0, 2.5, 3.5]
