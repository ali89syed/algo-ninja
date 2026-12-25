"""Every real client is built with a time limit (offline: nothing is sent).

The Alpaca SDK sends requests without a timeout, so each place that builds an Alpaca client
must wrap it. These tests build the real clients with fake keys and stop the first request
before it leaves the machine, checking the timeout it would have used.
"""

import pytest
import requests
from pydantic import SecretStr

from algoninja import failures
from algoninja.config import settings


class Stopped(Exception):
    """Raised instead of sending the request."""


@pytest.fixture
def fake_keys(monkeypatch):
    for field in ("alpaca_api_key", "alpaca_secret_key", "openai_api_key", "tavily_api_key"):
        monkeypatch.setattr(settings, field, SecretStr("test-value"))
    monkeypatch.setattr(settings, "openai_model", "test-model")


@pytest.fixture
def captured(monkeypatch):
    seen = []

    def stop(self, method, url, **options):
        seen.append(options.get("timeout"))
        raise Stopped

    monkeypatch.setattr(requests.Session, "request", stop)
    return seen


def test_the_paper_broker_client_times_out(fake_keys, captured):
    from algoninja.execution.paper_broker import make_trading_client
    with pytest.raises(Stopped):
        make_trading_client().get_account()
    assert captured == [failures.BROKER_TIMEOUT_SECONDS]


def test_the_gateway_client_times_out(fake_keys, captured):
    from algoninja.execution.gateway import _paper_client
    with pytest.raises(Stopped):
        _paper_client().get_clock()
    assert captured == [failures.BROKER_TIMEOUT_SECONDS]


def test_the_market_data_client_times_out(fake_keys, captured):
    from alpaca.data.requests import StockLatestQuoteRequest

    from algoninja.tools.market_data import make_data_client
    with pytest.raises(Stopped):
        make_data_client(settings).get_stock_latest_quote(
            StockLatestQuoteRequest(symbol_or_symbols="AAPL"))
    assert captured == [failures.BROKER_TIMEOUT_SECONDS]


def test_the_mcp_server_data_load_times_out(fake_keys, captured):
    from algoninja.mcp_servers.market_analytics import load_bars
    with pytest.raises(Stopped):
        load_bars("AAPL")
    assert captured == [failures.BROKER_TIMEOUT_SECONDS]


def test_the_research_model_has_a_timeout_and_retries(fake_keys, monkeypatch):
    from algoninja.agents import market_research
    seen = {}
    monkeypatch.setattr(market_research, "ChatOpenAI", lambda **options: seen.update(options))
    monkeypatch.setattr(market_research, "create_deep_agent", lambda **options: "agent")
    assert market_research.build_market_research_agent() == "agent"
    assert seen["timeout"] == failures.MODEL_TIMEOUT_SECONDS
    assert seen["max_retries"] == failures.MODEL_RETRIES


def test_the_knowledge_model_has_a_timeout_and_retries(monkeypatch):
    from types import SimpleNamespace

    from algoninja.rag import knowledge
    seen = {}

    class Model:
        def __init__(self, **options):
            seen.update(options)

        def invoke(self, messages):
            return SimpleNamespace(content="answer")

    monkeypatch.setattr("langchain_openai.ChatOpenAI", Model)
    assert knowledge.generate_answer("q", [{"source": "a.md", "text": "t"}]) == "answer"
    assert seen["timeout"] == failures.MODEL_TIMEOUT_SECONDS
    assert seen["max_retries"] == failures.MODEL_RETRIES


def test_news_search_passes_a_timeout_to_tavily(fake_keys, monkeypatch):
    from algoninja.tools import web_search
    seen = {}

    class Client:
        def search(self, **options):
            seen.update(options)
            return {"results": []}

    monkeypatch.setattr(web_search, "make_client", Client)
    web_search.search_market_news("AAPL")
    assert seen["timeout"] == web_search.SEARCH_TIMEOUT_SECONDS
