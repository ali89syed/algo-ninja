"""The Market intelligence tab must work in replay mode too (research is read-only)."""

from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

APP = Path(__file__).parent.parent / "ui" / "algoninja_app.py"


class FakeWorkflow:
    async def ainvoke(self, state):
        assert state["mode"] == "research"
        return {"research_reports": {state["symbols"][0]: "Catalyst report with sources."},
                "errors": [], "status": "research_complete"}


def test_research_button_is_enabled_in_replay_and_shows_the_report():
    with patch("algoninja.workflows.trading_workflow.build_trading_workflow", FakeWorkflow), \
         patch("algoninja.storage.trade_journal.records", return_value=[]):
        at = AppTest.from_file(str(APP), default_timeout=30).run()
        button = next(b for b in at.button if b.label == "Research recent catalysts")
        assert not button.disabled
        button.click().run()

    assert not at.exception
    assert not at.error
    report = at.session_state["report"]
    assert "Catalyst report" in report["research_reports"]["SPY"]
