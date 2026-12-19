"""The UI explicitly approves one exact, normalized proposal for five minutes."""
import hashlib
import json
from datetime import UTC, datetime


def fingerprint(proposal):
    return hashlib.sha256(json.dumps(proposal, sort_keys=True, allow_nan=False,
                                     separators=(",", ":")).encode()).hexdigest()

def approve(proposal):
    return {"proposal_hash": fingerprint(proposal), "approved_at": datetime.now(UTC).isoformat()}

def check_approval(proposal, approval):
    try:
        age = (datetime.now(UTC)-datetime.fromisoformat(approval["approved_at"])).total_seconds()
        return 0 <= age <= 300 and approval["proposal_hash"] == fingerprint(proposal)
    except (KeyError, TypeError, ValueError):
        return False
