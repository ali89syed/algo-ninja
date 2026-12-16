"""Worked example: buy at $100, ATR is $2, stop 2 ATRs away, target 2x the risk."""

import pytest

from algoninja.tools.risk_management import (
    calculate_position_size,
    calculate_risk_reward,
    calculate_stop_loss,
    calculate_take_profit,
)


@pytest.mark.parametrize("side, expected", [("long", 96.0), ("short", 104.0)])
def test_stop_loss(side, expected):
    assert calculate_stop_loss(100.0, atr_value=2.0, multiplier=2.0, side=side) == expected


@pytest.mark.parametrize("side, stop, expected", [("long", 96.0, 108.0), ("short", 104.0, 92.0)])
def test_take_profit(side, stop, expected):
    assert calculate_take_profit(100.0, stop, reward_ratio=2.0, side=side) == expected


def test_position_size_rounds_down_to_whole_shares():
    # 1% of $10,000 is $100 of risk. Each share risks $3, so 33.33 becomes 33.
    assert calculate_position_size(10_000, 0.01, entry_price=100.0, stop_loss=97.0) == 33


def test_position_size_is_zero_when_one_share_risks_too_much():
    assert calculate_position_size(100, 0.01, entry_price=100.0, stop_loss=96.0) == 0


def test_risk_reward():
    assert calculate_risk_reward(100.0, stop_loss=96.0, take_profit=108.0) == 2.0


def test_invalid_side_is_rejected():
    with pytest.raises(ValueError):
        calculate_stop_loss(100.0, 2.0, 2.0, side="sideways")
    with pytest.raises(ValueError):
        calculate_take_profit(100.0, 96.0, 2.0, side="sideways")


def test_zero_risk_is_rejected():
    with pytest.raises(ValueError):
        calculate_position_size(10_000, 0.01, entry_price=100.0, stop_loss=100.0)
    with pytest.raises(ValueError):
        calculate_risk_reward(100.0, stop_loss=100.0, take_profit=108.0)
