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
    stop_distance = atr_value * multiplier

    # 2. If side is "long":
    #    subtract distance from entry price.
    if side == "long":
        return entry_price - stop_distance

    # 3. If side is "short":
    #    add distance to entry price.
    if side == "short":
        return entry_price + stop_distance

    # 4. Raise ValueError for an invalid side.

    raise ValueError(f"Invalid side: {side}. Must be 'long' or 'short'.")


def calculate_take_profit(
    entry_price: float, stop_loss: float, reward_ratio: float, side: str
) -> float:
    """Calculate a target using a reward-to-risk ratio."""

    # 1. Calculate risk distance:
    #    abs(entry_price - stop_loss)
    risk_distance = abs(entry_price - stop_loss)

    # 2. Calculate reward distance:
    #    risk distance * reward_ratio
    reward_distance = risk_distance * reward_ratio

    # 3. For long, add reward distance to entry.
    if side == "long":
        return entry_price + reward_distance

    # 4. For short, subtract reward distance from entry.
    if side == "short":
        return entry_price - reward_distance

    # 5. Raise ValueError for an invalid side.
    raise ValueError(f"Invalid side: {side}. Must be 'long' or 'short'.")


def calculate_position_size(
    account_equity: float, risk_pct: float, entry_price: float, stop_loss: float
) -> int:
    """Calculate risk-based position size in whole shares.

    `risk_pct` is a fraction: 0.01 means 1% of the account.
    """

    # 1. Calculate the dollar risk budget:
    #    account_equity * risk_pct
    dollar_risk = account_equity * risk_pct

    # 2. Calculate risk per share:
    #    abs(entry_price - stop_loss)
    risk_per_share = abs(entry_price - stop_loss)

    # 3. If risk per share is zero:
    #    raise ValueError.
    if risk_per_share == 0:
        raise ValueError("Risk per share cannot be zero.")

    # 4. Divide dollar risk by risk per share.
    position_size = dollar_risk / risk_per_share

    # 5. Round down to a whole number.
    #    Hint: math.floor()
    position_size = math.floor(position_size)

    # 6. Return the quantity.
    return position_size


def calculate_risk_reward(entry_price: float, stop_loss: float, take_profit: float) -> float:
    """Calculate the potential reward relative to risk."""

    # 1. Calculate risk distance.
    risk_distance = abs(entry_price - stop_loss)

    # 2. Calculate reward distance.
    reward_distance = abs(take_profit - entry_price)

    # 3. If risk distance is zero:
    #    raise ValueError.
    if risk_distance == 0:
        raise ValueError("Risk distance cannot be zero.")

    # 4. Return reward divided by risk.
    return reward_distance / risk_distance
