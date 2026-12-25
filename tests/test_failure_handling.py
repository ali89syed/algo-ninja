"""What happens when something goes wrong: timeouts, bad keys, dead services, a full journal.

Every test is offline. Services are replaced with fakes that fail on purpose.
"""

import asyncio
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from pydantic import SecretStr
from streamlit.testing.v1 import AppTest

from algoninja import failures
from algoninja.agents import assistant, market_research
from algoninja.execution import gateway
from algoninja.execution.approval import approve
from algoninja.execution.gateway import client_order_id, submit_paper_trade
from algoninja.tools import web_search
from algoninja.workflows import nodes
from algoninja.workflows.demo_mvp import DEMO_ACCOUNT
from algoninja.workflows.state import create_initial_state

SECRET = "sk-secret-value-1234567890"
APP = Path(__file__).parent.parent / "ui" / "algoninja_app.py"


# Fake exceptions named like the real provider ones, so we do not import every library.
class RateLimitError(Exception):
    pass


class AuthenticationError(Exception):
    pass


class APIConnectionError(Exception):
    pass


class TransientError(Exception):
    pass


# ---------- explain_failure ----------

@pytest.mark.parametrize("error, expected", [
    (RateLimitError(SECRET), "limiting requests"),
    (AuthenticationError(SECRET), "rejected the API key"),
    (APIConnectionError(SECRET), "Could not reach"),
    (TimeoutError(SECRET), "took too long"),
    (sqlite3.OperationalError(SECRET), "trade journal"),
    (RuntimeError(SECRET), "Something unexpected"),
])
def test_explanations_are_friendly_and_never_contain_the_error_text(error, expected):
    text = failures.explain_failure(error)
    assert expected in text
    assert SECRET not in text


def test_user_facing_errors_show_their_own_message():
    assert failures.explain_failure(failures.UserFacingError("Bars are stale.")) == "Bars are stale."


def test_a_grouped_error_is_unwrapped():
    group = BaseExceptionGroup("tasks", [RateLimitError(SECRET)])
    assert "limiting requests" in failures.explain_failure(group)


def test_with_deadline_stops_a_hanging_call():
    async def hang():
        await asyncio.sleep(5)

    with pytest.raises(failures.AgentTimeout) as caught:
        asyncio.run(failures.with_deadline(hang(), 0.05, "The agent"))
    assert "did not finish" in str(caught.value)


# ---------- credentials ----------

def set_keys(monkeypatch, *, openai="", tavily="", alpaca=""):
    """Set every field service_status() reads, so the result never depends on a local .env."""
    s = failures.settings
    monkeypatch.setattr(s, "openai_model", "test-model")
    monkeypatch.setattr(s, "openai_api_key", SecretStr(openai))
    monkeypatch.setattr(s, "tavily_api_key", SecretStr(tavily))
    monkeypatch.setattr(s, "alpaca_api_key", SecretStr(alpaca))
    monkeypatch.setattr(s, "alpaca_secret_key", SecretStr(alpaca))


def test_service_status_reports_only_booleans(monkeypatch):
    set_keys(monkeypatch, openai=SECRET)
    status = failures.service_status()
    assert status == {"OpenAI": True, "Tavily": False, "Alpaca": False}


def test_missing_credentials_name_the_service_not_the_value(monkeypatch):
    set_keys(monkeypatch, openai=SECRET)
    with pytest.raises(failures.MissingCredentials) as caught:
        failures.check_credentials("OpenAI", "Tavily")
    assert "Tavily" in str(caught.value)
    assert "OpenAI" not in str(caught.value)
    assert SECRET not in str(caught.value)


def test_the_request_timeout_is_applied_unless_a_call_sets_its_own():
    seen = []
    client = SimpleNamespace(_session=SimpleNamespace(request=lambda m, u, **o: seen.append(o)))
    failures.with_request_timeout(client, 7)
    client._session.request("GET", "x")
    client._session.request("GET", "x", timeout=2)
    assert seen == [{"timeout": 7}, {"timeout": 2}]


# ---------- news search ----------

class FlakyTavily:
    def __init__(self, errors):
        self.errors = list(errors)
        self.calls = []

    def search(self, **options):
        self.calls.append(options)
        if self.errors:
            raise self.errors.pop(0)
        return {"results": []}


def use_tavily(monkeypatch, fake):
    monkeypatch.setattr(web_search, "make_client", lambda: fake)
    monkeypatch.setattr(web_search, "RETRY_DELAY_SECONDS", 0)


def test_a_temporary_search_failure_is_retried_once(monkeypatch):
    fake = FlakyTavily([TransientError(SECRET)])
    use_tavily(monkeypatch, fake)
    assert web_search.search_market_news("NVDA") == []
    assert len(fake.calls) == 2
    assert fake.calls[0]["timeout"] == web_search.SEARCH_TIMEOUT_SECONDS


def test_a_rejected_key_is_not_retried(monkeypatch):
    class InvalidAPIKeyError(Exception):
        pass

    fake = FlakyTavily([InvalidAPIKeyError(SECRET)])
    use_tavily(monkeypatch, fake)
    with pytest.raises(web_search.SearchFailed) as caught:
        web_search.search_market_news("NVDA")
    assert len(fake.calls) == 1
    assert SECRET not in str(caught.value)


def test_two_failures_raise_search_failed_without_the_secret(monkeypatch):
    use_tavily(monkeypatch, FlakyTavily([TransientError(SECRET), TransientError(SECRET)]))
    with pytest.raises(web_search.SearchFailed) as caught:
        web_search.search_market_news("NVDA")
    assert SECRET not in str(caught.value)


def test_the_research_tool_returns_the_error_to_the_agent(monkeypatch):
    use_tavily(monkeypatch, FlakyTavily([TransientError(), TransientError()]))
    result = market_research.search_news_safely("NVDA")
    assert "error" in result and "instruction" in result


# ---------- workflow nodes ----------

def scan_state():
    return create_initial_state(["AAPL", "MSFT"])


def test_scan_node_reports_a_failed_scan_instead_of_no_signals(monkeypatch):
    async def broken():
        raise RateLimitError(SECRET)

    monkeypatch.setattr(nodes, "build_agent", broken)
    result = asyncio.run(nodes.trading_strategy_node(scan_state()))
    assert result["status"] == "scan_failed"
    assert result["candidates"] == []
    assert "limiting requests" in result["errors"][-1]
    assert SECRET not in result["errors"][-1]


def test_scan_node_stops_an_agent_that_never_answers(monkeypatch):
    class Hanging:
        async def ainvoke(self, _):
            await asyncio.sleep(5)

    async def build():
        return Hanging()

    monkeypatch.setattr(nodes, "build_agent", build)
    monkeypatch.setattr(nodes, "AGENT_TIMEOUT_SECONDS", 0.05)
    result = asyncio.run(nodes.trading_strategy_node(scan_state()))
    assert result["status"] == "scan_failed"
    assert "did not finish" in result["errors"][-1]


class ResearchAgent:
    """Fails for one symbol (with a secret in the message) and works for the others."""

    async def ainvoke(self, payload):
        question = payload["messages"][0]["content"]
        if "MSFT" in question:
            raise APIConnectionError(SECRET)
        return {"messages": [SimpleNamespace(content="Report text")]}


def test_one_failing_symbol_does_not_lose_the_others(monkeypatch):
    monkeypatch.setattr(nodes, "build_market_research_agent", lambda: ResearchAgent())
    state = create_initial_state(["AAPL", "MSFT"], mode="research")
    result = asyncio.run(nodes.market_research_node(state))
    assert list(result["research_reports"]) == ["AAPL"]
    assert result["status"] == "research_incomplete"
    assert "MSFT" in result["errors"][0]
    assert SECRET not in " ".join(result["errors"])


def test_an_empty_research_report_is_flagged(monkeypatch):
    class Silent:
        async def ainvoke(self, _):
            return {"messages": [SimpleNamespace(content="  ")]}

    monkeypatch.setattr(nodes, "build_market_research_agent", lambda: Silent())
    state = create_initial_state(["AAPL"], mode="research")
    result = asyncio.run(nodes.market_research_node(state))
    assert result["research_reports"] == {}
    assert result["status"] == "research_incomplete"


def test_research_that_cannot_start_is_reported(monkeypatch):
    def broken():
        raise failures.MissingCredentials("Not configured: Tavily.")

    monkeypatch.setattr(nodes, "build_market_research_agent", broken)
    state = create_initial_state(["AAPL"], mode="research")
    result = asyncio.run(nodes.market_research_node(state))
    assert result["status"] == "research_failed"
    assert "Not configured: Tavily" in result["errors"][-1]


# ---------- assistant ----------

def test_assistant_times_out_with_a_clear_message(monkeypatch):
    class Hanging:
        async def ainvoke(self, *args, **kwargs):
            await asyncio.sleep(5)

    monkeypatch.setattr(assistant, "AGENT_TIMEOUT_SECONDS", 0.05)
    with pytest.raises(failures.AgentTimeout):
        asyncio.run(assistant.ask_assistant("Analyze AAPL", agent=Hanging()))


def test_assistant_replaces_an_empty_answer(monkeypatch):
    class Silent:
        async def ainvoke(self, *args, **kwargs):
            return {"messages": [SimpleNamespace(content="", type="ai", tool_calls=[])]}

    report = asyncio.run(assistant.ask_assistant("Analyze AAPL", agent=Silent()))
    assert report["answer"] == assistant.NO_ANSWER


# ---------- knowledge answer ----------

def test_knowledge_answer_falls_back_to_the_notes_when_the_model_fails():
    from algoninja.rag import knowledge

    class Broken:
        def __init__(self, **options):
            raise RateLimitError(SECRET)

    with patch("langchain_openai.ChatOpenAI", Broken):
        result = knowledge.answer_question("How does ATR affect risk sizing?")
    assert result["degraded"] is True
    assert result["generated"] is False
    assert result["sources"]
    assert SECRET not in result["answer"]


# ---------- gateway and journal ----------

PROPOSAL = {"symbol": "AAPL", "strategy": "EMA 20/50 Momentum", "side": "long",
            "entry_price": 100.0, "stop_loss": 96.0, "take_profit": 108.0, "quantity": 25,
            "risk_reward": 2.0, "mode": "live", "last_session": "2026-12-18"}


def submit_with_journal_down(tmp_path, order_side_effect=None, lookup_fails=False):
    approval = approve(PROPOSAL, tmp_path / "journal.db")
    order = MagicMock(id="fake-order", filled_qty="0", client_order_id=client_order_id(PROPOSAL))
    order.status.value = "accepted"
    # The first lookup asks "was this order already recorded?". Only the one after the
    # claim fails when lookup_fails is set.
    lookups = {"side_effect": [None, sqlite3.OperationalError("disk full")]} if lookup_fails else {}
    with patch.object(gateway, "_paper_client") as make, \
         patch.object(gateway, "snapshot", return_value=(DEMO_ACCOUNT, [], [])), \
         patch.object(gateway, "_verify_signal"), patch.object(gateway, "_verify_market"), \
         patch.object(gateway, "build_order_request"), \
         patch.object(gateway.journal, "update", side_effect=sqlite3.OperationalError("full")), \
         patch.object(gateway.journal, "get_record", **lookups) as get_record:
        if not lookup_fails:
            get_record.return_value = None
        client = make.return_value
        client.submit_order.return_value = order
        client.submit_order.side_effect = order_side_effect
        client.get_order_by_client_id.return_value = order
        return submit_paper_trade(PROPOSAL, approval, tmp_path / "journal.db")


def test_an_accepted_order_is_reported_even_if_the_journal_cannot_be_updated(tmp_path):
    receipt = submit_with_journal_down(tmp_path)
    assert receipt["broker_status"] == "accepted"
    assert receipt["journal_warning"]


def test_uncertain_submission_with_the_journal_down_says_to_check_alpaca(tmp_path):
    receipt = submit_with_journal_down(tmp_path, order_side_effect=TimeoutError, lookup_fails=True)
    assert receipt["status"] == "unknown"
    assert "do not retry" in receipt["message"]


# ---------- the app ----------

def run_app_live():
    at = AppTest.from_file(str(APP), default_timeout=30).run()
    at.sidebar.radio[0].set_value("live").run()
    return at


def test_a_failed_account_read_is_explained_in_plain_language():
    with patch("algoninja.execution.gateway._paper_client", return_value=object()), \
         patch("algoninja.execution.gateway.snapshot", side_effect=APIConnectionError(SECRET)), \
         patch("algoninja.storage.trade_journal.records", return_value=[]):
        at = run_app_live()
        next(b for b in at.sidebar.button if b.label == "Refresh paper account").click().run()
    assert not at.exception
    shown = " ".join(e.value for e in at.error)
    assert "Could not reach a service" in shown
    assert SECRET not in shown


def test_a_failed_scan_is_not_shown_as_no_signal():
    async def failed_scan(*args):
        return {"thread_id": "t1", "pending": None, "values": {
            "strategy_results": [], "trade_proposals": [], "rejected_proposals": [],
            "research_reports": {}, "status": "scan_failed", "receipt": None,
            "errors": ["Scan could not run: A service took too long to respond."]}}

    with patch("algoninja.execution.gateway._paper_client", return_value=object()), \
         patch("algoninja.execution.gateway.snapshot", return_value=(DEMO_ACCOUNT, [], [])), \
         patch("algoninja.workflows.runner.start_scan", failed_scan), \
         patch("algoninja.storage.trade_journal.records", return_value=[]):
        at = run_app_live()
        next(b for b in at.sidebar.button if b.label == "Refresh paper account").click().run()
        next(b for b in at.button if b.label == "Scan market").click().run()
    assert not at.exception
    assert any("could not run" in e.value for e in at.error)
    assert not any("No fresh qualified BUY setup" in i.value for i in at.info)
