"""Every test gets its own journal and checkpoint files, so no test can touch data/runtime/."""
import pytest

from algoninja.storage import trade_journal
from algoninja.workflows import runner


@pytest.fixture(autouse=True)
def temporary_runtime_files(tmp_path, monkeypatch):
    monkeypatch.setattr(trade_journal, "DEFAULT_PATH", tmp_path / "trade_journal.sqlite3")
    monkeypatch.setattr(runner, "CHECKPOINT_PATH", tmp_path / "checkpoints.sqlite3")
