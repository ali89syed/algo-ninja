"""Live, read-only: make each external service fail on purpose and check what the user sees.

Uses a tiny timeout or an invalid key against the real Alpaca, Tavily and OpenAI APIs.
Places no orders and prints only exception types and the plain explanations, never keys.
"""
import time

from algoninja.failures import explain_failure, with_request_timeout


def show(name, function):
    start = time.monotonic()
    try:
        function()
    except Exception as error:  # noqa: BLE001 - reporting the failure is the point
        seconds = time.monotonic() - start
        print(f"PASS {name}: {type(error).__name__} after {seconds:.1f}s -> "
              f"{explain_failure(error)}")
        return
    print(f"FAIL {name}: no error was raised")


def alpaca_timeout():
    from alpaca.trading.client import TradingClient

    from algoninja.config import settings
    client = TradingClient(settings.alpaca_api_key.get_secret_value(),
                           settings.alpaca_secret_key.get_secret_value(), paper=True)
    with_request_timeout(client, 0.001).get_clock()


def tavily_timeout_with_retry():
    from algoninja.tools import web_search
    attempts = []
    real_client = web_search.make_client

    def counting_client():
        attempts.append(1)
        return real_client()

    web_search.make_client, web_search.SEARCH_TIMEOUT_SECONDS = counting_client, 0.001
    try:
        web_search.search_market_news("AAPL earnings")
    finally:
        print(f"     Tavily attempts made: {len(attempts)} (expected 2: one retry)")
        web_search.make_client, web_search.SEARCH_TIMEOUT_SECONDS = real_client, 20


def tavily_bad_key_not_retried():
    from tavily import TavilyClient

    from algoninja.tools import web_search
    attempts = []

    def bad_client():
        attempts.append(1)
        return TavilyClient(api_key="tvly-invalid-key-for-testing")

    real_client, web_search.make_client = web_search.make_client, bad_client
    try:
        web_search.search_market_news("AAPL earnings")
    finally:
        print(f"     Tavily attempts made: {len(attempts)} (expected 1: a bad key is not retried)")
        web_search.make_client = real_client


def openai_timeout():
    from langchain_openai import ChatOpenAI

    from algoninja.config import settings
    ChatOpenAI(model=settings.openai_model, timeout=0.001, max_retries=1).invoke("Say hi")


def openai_bad_key():
    from langchain_openai import ChatOpenAI

    from algoninja.config import settings
    ChatOpenAI(model=settings.openai_model, api_key="sk-invalid-key-for-testing",
               max_retries=0).invoke("Say hi")


if __name__ == "__main__":
    show("Alpaca request timeout", alpaca_timeout)
    show("Tavily timeout, retried once", tavily_timeout_with_retry)
    show("Tavily invalid key", tavily_bad_key_not_retried)
    show("OpenAI request timeout", openai_timeout)
    show("OpenAI invalid key", openai_bad_key)
