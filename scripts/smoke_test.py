"""Check that each external service accepts our credentials.

Read-only: this never places an order. Run with:
    uv run python scripts/smoke_test.py
"""

from datetime import UTC, datetime

from alpaca.trading.client import TradingClient
from langsmith import Client as LangSmithClient
from openai import OpenAI
from tavily import TavilyClient

from algoninja.config import settings
from algoninja.tools import market_data


def check_alpaca() -> str:
    if not settings.alpaca_paper:
        raise RuntimeError("ALPACA_PAPER must be true")
    trading_client = TradingClient(
        settings.alpaca_api_key.get_secret_value(),
        settings.alpaca_secret_key.get_secret_value(),
        paper=True,
    )
    account = trading_client.get_account()
    last_session = market_data.find_last_completed_session(trading_client, datetime.now(UTC))
    data_client = market_data.make_data_client(settings)
    bars = market_data.fetch_daily_bars(data_client, "SPY", last_session)
    return (
        f"account {account.status.value}; SPY: {len(bars)} bars, "
        f"columns {list(bars.columns)}, latest completed {bars.index[-1]}"
    )


def check_openai() -> str:
    client = OpenAI(api_key=settings.openai_api_key.get_secret_value())
    reply = client.responses.create(model=settings.openai_model, input="Reply with one word: ready")
    client.models.retrieve(settings.research_model)  # fails if the model name is wrong
    return f"model replied {reply.output_text!r}; research model is available"


def check_tavily() -> str:
    client = TavilyClient(api_key=settings.tavily_api_key.get_secret_value())
    response = client.search("S&P 500 market news today", max_results=3, topic="news")
    return f"{len(response['results'])} search results"


def check_langsmith() -> str:
    list(LangSmithClient().list_projects(limit=1))
    return "connected"


def main() -> None:
    checks = [
        ("Alpaca", check_alpaca),
        ("OpenAI", check_openai),
        ("Tavily", check_tavily),
        ("LangSmith", check_langsmith),
    ]
    failures = 0
    for name, check in checks:
        try:
            print(f"OK    {name}: {check()}")
        except Exception as error:  # noqa: BLE001 - report every failed service
            failures += 1
            # Error text from a provider can echo parts of a key, so only our own
            # market data messages are printed in full.
            detail = str(error) if isinstance(error, market_data.BadMarketData) else ""
            status = getattr(error, "status_code", "")
            print(f"FAIL  {name}: {type(error).__name__} {status} {detail}".rstrip())
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
