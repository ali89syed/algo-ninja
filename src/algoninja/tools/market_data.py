"""Completed daily price bars from Alpaca, with validation.

A "bar" is one day's open, high, low, close and volume. Strategies only ever see
bars that passed `validate_bars`, so bad or stale data cannot become a trade.
"""

from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from alpaca.data.enums import Adjustment, DataFeed
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import GetCalendarRequest

from algoninja.config import Settings
from algoninja.failures import UserFacingError, with_request_timeout

MARKET_TIMEZONE = ZoneInfo("America/New_York")
PRICE_COLUMNS = ["open", "high", "low", "close"]
BAR_COLUMNS = PRICE_COLUMNS + ["volume"]
MINIMUM_BARS = 150
HISTORY_DAYS = 400  # calendar days, roughly 275 trading days


class BadMarketData(UserFacingError):
    """The bars are missing, invalid, too few or out of date."""


def make_data_client(settings: Settings) -> StockHistoricalDataClient:
    return with_request_timeout(StockHistoricalDataClient(
        settings.alpaca_api_key.get_secret_value(),
        settings.alpaca_secret_key.get_secret_value(),
    ))


def find_last_completed_session(trading_client: TradingClient, now: datetime) -> date:
    """Return the most recent trading day whose market close is already past.

    `now` must include a timezone. Alpaca's calendar handles weekends and holidays.
    """
    today = now.astimezone(MARKET_TIMEZONE).date()
    request = GetCalendarRequest(start=today - timedelta(days=14), end=today)
    sessions = trading_client.get_calendar(request)

    # Alpaca gives session close times as New York wall-clock time with no timezone.
    closed = [s.date for s in sessions if s.close.replace(tzinfo=MARKET_TIMEZONE) <= now]
    if not closed:
        raise BadMarketData("No completed trading session found in the last 14 days")
    return max(closed)


def fetch_daily_bars(
    data_client: StockHistoricalDataClient, symbol: str, last_session: date
) -> pd.DataFrame:
    """Download daily bars up to and including `last_session`, then validate them."""
    request = StockBarsRequest(
        symbol_or_symbols=symbol,
        timeframe=TimeFrame.Day,
        start=datetime.combine(last_session - timedelta(days=HISTORY_DAYS), datetime.min.time()),
        adjustment=Adjustment.SPLIT,  # without this, a stock split looks like a crash
        feed=DataFeed.IEX,  # the feed included with free Alpaca accounts
    )
    response = data_client.get_stock_bars(request)
    if not response.data.get(symbol):
        raise BadMarketData(f"{symbol}: Alpaca returned no bars")

    bars = response.df.loc[symbol]
    bars.index = bars.index.tz_convert(MARKET_TIMEZONE).date
    bars = bars[BAR_COLUMNS]

    # Today's bar is still changing while the market is open, so drop it.
    bars = bars[bars.index <= last_session]

    validate_bars(bars, symbol, last_session)
    return bars


def load_bars_csv(path: Path) -> pd.DataFrame:
    """Load saved bars for tests and replay mode."""
    bars = pd.read_csv(path, parse_dates=["date"])
    bars.index = bars.pop("date").dt.date
    return bars[BAR_COLUMNS]


def validate_bars(bars: pd.DataFrame, symbol: str, last_session: date) -> None:
    """Raise BadMarketData if the bars cannot be trusted."""
    if len(bars) < MINIMUM_BARS:
        raise BadMarketData(f"{symbol}: need {MINIMUM_BARS} bars, got {len(bars)}")
    if bars[BAR_COLUMNS].isna().any().any():
        raise BadMarketData(f"{symbol}: some values are missing")
    if (bars[PRICE_COLUMNS] <= 0).any().any():
        raise BadMarketData(f"{symbol}: prices must be positive")
    if (bars["high"] < bars[["open", "close", "low"]].max(axis=1)).any():
        raise BadMarketData(f"{symbol}: a high is below the open, close or low")
    if (bars["low"] > bars[["open", "close"]].min(axis=1)).any():
        raise BadMarketData(f"{symbol}: a low is above the open or close")
    if not bars.index.is_monotonic_increasing or bars.index.has_duplicates:
        raise BadMarketData(f"{symbol}: dates are out of order or repeated")
    if bars.index[-1] != last_session:
        raise BadMarketData(
            f"{symbol}: stale data, latest bar is {bars.index[-1]}, expected {last_session}"
        )
    if not np.isfinite(bars[BAR_COLUMNS].to_numpy()).all():
        raise BadMarketData(f"{symbol}: non-finite values detected")
    if (bars["volume"] < 0).any():
        raise BadMarketData(f"{symbol}: negative volume detected")
