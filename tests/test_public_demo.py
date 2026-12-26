"""PUBLIC_DEMO=true: the public server offers Demo replay only, enforced in the backend too."""

import asyncio
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import SecretStr
from streamlit.testing.v1 import AppTest

from algoninja import failures
from algoninja.config import Settings, settings
from algoninja.execution import gateway
from algoninja.storage import trade_journal as journal
from algoninja.workflows import runner
from algoninja.workflows.demo_mvp import DEMO_ACCOUNT

APP = Path(__file__).parent.parent / "ui" / "algoninja_app.py"


@pytest.fixture
def public_demo(monkeypatch):
    monkeypatch.setattr(settings, "public_demo", True)


def test_the_setting_is_off_unless_asked_for(monkeypatch):
    monkeypatch.delenv("PUBLIC_DEMO", raising=False)
    assert Settings(_env_file=None).public_demo is False
    monkeypatch.setenv("PUBLIC_DEMO", "true")
    assert Settings(_env_file=None).public_demo is True


def test_live_scans_are_refused(public_demo):
    with pytest.raises(failures.PublicDemoRestricted):
        asyncio.run(runner.start_scan(["AAPL"], "live", DEMO_ACCOUNT, [], []))


def test_replay_still_works(public_demo):
    started = asyncio.run(runner.start_scan(["AAPL"], "replay", DEMO_ACCOUNT, [], []))
    assert started["pending"]["step"] == "approve"


def test_the_gateway_refuses_before_contacting_the_broker(public_demo):
    with patch.object(gateway, "_paper_client") as client, pytest.raises(ValueError,
                                                                          match="public demo"):
        gateway.submit_paper_trade({"mode": "live"}, {})
    client.assert_not_called()


def test_no_agent_can_start_even_with_keys(public_demo, monkeypatch):
    for field in ("openai_api_key", "tavily_api_key", "alpaca_api_key", "alpaca_secret_key"):
        monkeypatch.setattr(settings, field, SecretStr("test-value"))
    monkeypatch.setattr(settings, "openai_model", "test-model")
    with pytest.raises(failures.PublicDemoRestricted):
        failures.check_credentials("OpenAI")


def test_the_app_offers_replay_only(public_demo):
    at = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not at.exception
    assert len(at.sidebar.radio) == 0  # no live mode to pick
    assert "Refresh paper account" not in {b.label for b in at.sidebar.button}
    assert "Research recent catalysts" not in {b.label for b in at.button}
    assert len(at.chat_input) == 0  # the AI assistant is off
    assert sum("public demo" in i.value for i in at.info) >= 3  # banner + two tabs

    # The replay flow still works end to end.
    for label in ("Run synthetic replay", "Approve exact proposal", "Simulate order"):
        next(b for b in at.button if b.label == label).click().run()
        assert not at.exception
    assert [row["status"] for row in journal.records()] == ["simulated_accepted"]
