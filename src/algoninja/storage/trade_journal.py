"""Local SQLite journal; atomic claims prevent repeated submission after reruns."""
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

DEFAULT_PATH = Path("data/runtime/trade_journal.sqlite3")

def connect(path=None):
    # The default is looked up at call time, so tests can point it at a temporary file.
    path = path or DEFAULT_PATH
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS trades (
        client_id TEXT PRIMARY KEY, mode TEXT NOT NULL, created_at TEXT NOT NULL,
        proposal TEXT NOT NULL, status TEXT NOT NULL, details TEXT NOT NULL)""")
    # Human approvals. The gateway only accepts an approval that was recorded here.
    db.execute("""CREATE TABLE IF NOT EXISTS approvals (
        approval_id TEXT PRIMARY KEY, proposal_hash TEXT NOT NULL, approved_at TEXT NOT NULL,
        proposal TEXT NOT NULL)""")
    db.commit()
    return db

def claim(client_id, mode, proposal, path=None):
    with closing(connect(path)) as db, db:
        cur = db.execute("INSERT OR IGNORE INTO trades VALUES (?, ?, ?, ?, ?, ?)",
                         (client_id, mode, datetime.now(UTC).isoformat(),
                          json.dumps(proposal, allow_nan=False), "pending", "{}"))
        return cur.rowcount == 1

def update(client_id, status, details, path=None):
    with closing(connect(path)) as db, db:
        db.execute("UPDATE trades SET status=?, details=? WHERE client_id=?",
                   (status, json.dumps(details, allow_nan=False), client_id))

def records(path=None):
    with closing(connect(path)) as db:
        return [dict(row) for row in db.execute("SELECT * FROM trades ORDER BY created_at DESC")]

def get_record(client_id, path=None):
    with closing(connect(path)) as db:
        row = db.execute("SELECT * FROM trades WHERE client_id=?", (client_id,)).fetchone()
        return dict(row) if row else None

def record_approval(approval, proposal, path=None):
    with closing(connect(path)) as db, db:
        db.execute("INSERT INTO approvals VALUES (?, ?, ?, ?)",
                   (approval["approval_id"], approval["proposal_hash"], approval["approved_at"],
                    json.dumps(proposal, allow_nan=False)))

def get_approval(approval_id, path=None):
    with closing(connect(path)) as db:
        row = db.execute("SELECT * FROM approvals WHERE approval_id=?", (approval_id,)).fetchone()
        return dict(row) if row else None
