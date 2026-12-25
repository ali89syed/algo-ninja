"""The Market scan tab drives the checkpointed workflow: scan, approve, submit (replay)."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from algoninja.storage import trade_journal as journal

APP = Path(__file__).parent.parent / "ui" / "algoninja_app.py"


def click(at, label):
    next(b for b in at.button if b.label == label).click().run()
    assert not at.exception, at.exception


def labels(at):
    return {b.label for b in at.button}


def test_replay_goes_through_approval_and_submit_in_the_workflow():
    at = AppTest.from_file(str(APP), default_timeout=30).run()
    click(at, "Run synthetic replay")
    assert "Approve exact proposal" in labels(at)
    assert "Simulate order" not in labels(at)  # submit only after approval
    assert journal.records() == []

    click(at, "Approve exact proposal")
    assert any("Approved for five minutes" in s.value for s in at.success)
    assert journal.records() == []

    click(at, "Simulate order")
    assert [row["status"] for row in journal.records()] == ["simulated_accepted"]
    assert "Approve exact proposal" not in labels(at)
    assert any("simulated_accepted" in str(j.value) for j in at.json)


def test_reject_in_the_app_sends_nothing():
    at = AppTest.from_file(str(APP), default_timeout=30).run()
    click(at, "Run synthetic replay")
    click(at, "Reject")
    assert any("Rejected" in i.value for i in at.info)
    assert journal.records() == []


def test_the_journal_tab_shows_the_performance_review():
    at = AppTest.from_file(str(APP), default_timeout=30).run()
    click(at, "Run synthetic replay")
    click(at, "Approve exact proposal")
    click(at, "Simulate order")
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Journal records"] == "1"
    assert metrics["Realized P&L"] == "Unavailable"  # replay never fills
