from types import SimpleNamespace

import pytest

from algoninja.config import settings
from algoninja.execution import paper_broker
from algoninja.execution.paper_broker import get_account_snapshot


class FakeTradingClient:
    """Stands in for Alpaca. Alpaca returns money as strings."""

    def get_account(self):
        return SimpleNamespace(
            equity="10000.50",
            buying_power="20000",
            cash="5000.25",
            status=SimpleNamespace(value="ACTIVE"),
            trading_blocked=False,
            account_blocked=False,
        )


def test_snapshot_converts_money_to_floats():
    account = get_account_snapshot(FakeTradingClient())
    assert account["equity"] == 10000.50
    assert account["buying_power"] == 20000.0
    assert account["cash"] == 5000.25


def test_snapshot_reports_status_and_blocks():
    account = get_account_snapshot(FakeTradingClient())
    assert account["status"] == "ACTIVE"
    assert account["trading_blocked"] is False
    assert account["account_blocked"] is False


def test_snapshot_is_labeled_paper_and_timestamped():
    account = get_account_snapshot(FakeTradingClient())
    assert account["paper"] is True
    assert account["retrieved_at"]


def test_live_trading_is_refused(monkeypatch):
    monkeypatch.setattr(settings, "alpaca_paper", False)
    with pytest.raises(ValueError):
        paper_broker.make_trading_client()
