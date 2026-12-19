"""Local SQLite journal; atomic claims prevent repeated submission after reruns."""
from contextlib import closing
from datetime import UTC, datetime
import json
from pathlib import Path
import sqlite3

DEFAULT_PATH = Path("data/runtime/trade_journal.sqlite3")

def connect(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS trades (
        client_id TEXT PRIMARY KEY, mode TEXT NOT NULL, created_at TEXT NOT NULL,
        proposal TEXT NOT NULL, status TEXT NOT NULL, details TEXT NOT NULL)""")
    db.commit()
    return db

def claim(client_id, mode, proposal, path=DEFAULT_PATH):
    with closing(connect(path)) as db, db:
        cur = db.execute("INSERT OR IGNORE INTO trades VALUES (?, ?, ?, ?, ?, ?)",
                         (client_id, mode, datetime.now(UTC).isoformat(),
                          json.dumps(proposal, allow_nan=False), "pending", "{}"))
        return cur.rowcount == 1

def update(client_id, status, details, path=DEFAULT_PATH):
    with closing(connect(path)) as db, db:
        db.execute("UPDATE trades SET status=?, details=? WHERE client_id=?",
                   (status, json.dumps(details, allow_nan=False), client_id))

def records(path=DEFAULT_PATH):
    with closing(connect(path)) as db:
        return [dict(row) for row in db.execute("SELECT * FROM trades ORDER BY created_at DESC")]

def get_record(client_id, path=DEFAULT_PATH):
    with closing(connect(path)) as db:
        row = db.execute("SELECT * FROM trades WHERE client_id=?", (client_id,)).fetchone()
        return dict(row) if row else None
