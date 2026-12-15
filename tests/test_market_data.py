from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from algoninja.tools import market_data

FIXTURE = Path(__file__).parents[1] / "data" / "fixtures" / "ema_crossover_bars.csv"
LAST_SESSION = date(2026, 12, 11)


@pytest.fixture
def bars():
    return market_data.load_bars_csv(FIXTURE)


def test_fixture_bars_are_valid(bars):
    market_data.validate_bars(bars, "TEST", LAST_SESSION)


def test_too_few_bars_are_rejected(bars):
    with pytest.raises(market_data.BadMarketData, match="need 150"):
        market_data.validate_bars(bars.tail(20), "TEST", LAST_SESSION)


def test_stale_bars_are_rejected(bars):
    with pytest.raises(market_data.BadMarketData, match="stale"):
        market_data.validate_bars(bars, "TEST", date(2026, 12, 14))


@pytest.mark.parametrize("bad_value", [None, 0, -5])
def test_bad_prices_are_rejected(bars, bad_value):
    bars.loc[bars.index[-1], "close"] = bad_value
    with pytest.raises(market_data.BadMarketData):
        market_data.validate_bars(bars, "TEST", LAST_SESSION)


class FakeCalendar:
    """Stands in for Alpaca's trading calendar: Friday the 11th and Monday the 14th."""

    def get_calendar(self, request):
        return [
            SimpleNamespace(date=date(2026, 12, day), close=datetime(2026, 12, day, 16, 0))
            for day in (11, 14)
        ]


@pytest.mark.parametrize(
    "now, expected",
    [
        (datetime(2026, 12, 14, 18, 0, tzinfo=UTC), date(2026, 12, 11)),  # market still open
        (datetime(2026, 12, 14, 22, 0, tzinfo=UTC), date(2026, 12, 14)),  # after the close
    ],
)
def test_last_completed_session(now, expected):
    assert market_data.find_last_completed_session(FakeCalendar(), now) == expected
