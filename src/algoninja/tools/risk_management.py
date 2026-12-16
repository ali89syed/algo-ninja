"""Risk calculations: where to stop, where to take profit and how many shares to buy.

These are plain arithmetic. The risk gate (a later step) decides whether a trade is
allowed; V1 only allows "long" trades, even though "short" is calculated here.
"""

import math


def calculate_stop_loss(
    entry_price: float, atr_value: float, multiplier: float, side: str
) -> float:
    """Calculate an ATR-based stop-loss price."""

    # 1. Calculate stop distance:
    #    ATR * multiplier

    # 2. If side is "long":
    #    subtract distance from entry price.

    # 3. If side is "short":
    #    add distance to entry price.

    # 4. Raise ValueError for an invalid side.

    raise NotImplementedError("Exercise 3a")


def calculate_take_profit(
    entry_price: float, stop_loss: float, reward_ratio: float, side: str
) -> float:
    """Calculate a target using a reward-to-risk ratio."""

    # 1. Calculate risk distance:
    #    abs(entry_price - stop_loss)

    # 2. Calculate reward distance:
    #    risk distance * reward_ratio

    # 3. For long, add reward distance to entry.

    # 4. For short, subtract reward distance from entry.

    # 5. Raise ValueError for an invalid side.

    raise NotImplementedError("Exercise 3b")


def calculate_position_size(
    account_equity: float, risk_pct: float, entry_price: float, stop_loss: float
) -> int:
    """Calculate risk-based position size in whole shares.

    `risk_pct` is a fraction: 0.01 means 1% of the account.
    """

    # 1. Calculate the dollar risk budget:
    #    account_equity * risk_pct

    # 2. Calculate risk per share:
    #    abs(entry_price - stop_loss)

    # 3. If risk per share is zero:
    #    raise ValueError.

    # 4. Divide dollar risk by risk per share.

    # 5. Round down to a whole number.
    #    Hint: math.floor()

    # 6. Return the quantity.

    raise NotImplementedError("Exercise 3c")


def calculate_risk_reward(entry_price: float, stop_loss: float, take_profit: float) -> float:
    """Calculate the potential reward relative to risk."""

    # 1. Calculate risk distance.

    # 2. Calculate reward distance.

    # 3. If risk distance is zero:
    #    raise ValueError.

    # 4. Return reward divided by risk.

    raise NotImplementedError("Exercise 3d")
