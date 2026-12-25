"""A human approves one exact, normalized proposal for five minutes.

The approval is bound to the proposal's hash and recorded in the journal. Only the
workflow's human-approval step calls approve(); the gateway and the replay simulator call
check_approval(), which also requires the recorded approval, so a hand-made approval
dictionary is refused.
"""
import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from uuid import uuid4

from algoninja.storage import trade_journal as journal

APPROVAL_SECONDS = 300  # an approval expires after five minutes


def fingerprint(proposal):
    return hashlib.sha256(json.dumps(proposal, sort_keys=True, allow_nan=False,
                                     separators=(",", ":")).encode()).hexdigest()

def approve(proposal, path=None):
    """Record a human approval of exactly this proposal and return it."""
    approval = {"approval_id": uuid4().hex, "proposal_hash": fingerprint(proposal),
                "approved_at": datetime.now(UTC).isoformat()}
    journal.record_approval(approval, proposal, path)
    return approval

def check_approval(proposal, approval, path=None):
    """True only for a recorded, unexpired approval of this exact proposal."""
    try:
        stored = journal.get_approval(approval["approval_id"], path)
        if (stored is None or stored["proposal_hash"] != approval["proposal_hash"]
                or stored["approved_at"] != approval["approved_at"]):
            return False
        age = (datetime.now(UTC)-datetime.fromisoformat(approval["approved_at"])).total_seconds()
        return 0 <= age <= APPROVAL_SECONDS and approval["proposal_hash"] == fingerprint(proposal)
    except (KeyError, TypeError, ValueError, sqlite3.Error):
        return False
