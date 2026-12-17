from datetime import datetime, timezone

from alpaca.trading.client import TradingClient

from algoninja.config import settings
from algoninja.tools.market_data import (
    make_data_client,
    find_last_completed_session,
    fetch_daily_bars,
)
from algoninja.strategies.ema_momentum import evaluate_strategy


def main():

    print("========== CLIENT INITIALIZATION ==========")

    data_client = make_data_client(settings)

    trading_client = TradingClient(
        api_key=settings.alpaca_api_key.get_secret_value(),
        secret_key=settings.alpaca_secret_key.get_secret_value(),
        paper=True,
    )

    print("PASS: Clients initialized")

    print("\n========== MARKET CALENDAR ==========")

    now = datetime.now(timezone.utc)

    last_session = find_last_completed_session(
        trading_client, now
    )

    print("Last completed session:", last_session)

    print("\n========== MARKET DATA ==========")

    bars = fetch_daily_bars(
        data_client,
        symbol="AAPL",
        last_session=last_session,
    )

    print("Data type:", type(bars))
    print("Shape:", bars.shape)
    print("Columns:", bars.columns.tolist())

    print("\nFirst 5 bars:")
    print(bars.head())

    print("\nLast 5 bars:")
    print(bars.tail())

    print("\nPASS: Market data retrieved and validated")

    print("\n========== STRATEGY EVALUATION ==========")

    result = evaluate_strategy(bars)

    for key, value in result.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()