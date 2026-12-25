"""Offline acceptance tests, also runnable via pytest."""
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

from algoninja.execution.approval import approve, check_approval, fingerprint
from algoninja.execution.gateway import client_order_id, submit_paper_trade
from algoninja.execution.trade_validator import normalize_proposal, validate_trade
from algoninja.rag.knowledge import retrieve
from algoninja.storage import trade_journal as journal
from algoninja.workflows.demo_mvp import DEMO_ACCOUNT, simulate_trade

PROPOSAL={"symbol":"AAPL","strategy":"EMA 20/50 Momentum","side":"long",
          "entry_price":100.0,"stop_loss":96.0,"take_profit":108.0,"quantity":25,
          "risk_reward":2.0,"mode":"replay","last_session":"synthetic-session","replay_id":"test"}

class TestMVP(unittest.TestCase):
    def test_valid(self):
        r=validate_trade(PROPOSAL,DEMO_ACCOUNT,[],[])
        self.assertTrue(r["valid"],r)
        self.assertEqual(r["planned_risk"],100)
    def test_invalid_proposals(self):
        for changes in ({"quantity":0},{"quantity":2.5},{"quantity":True},
                        {"entry_price":float("nan")},{"stop_loss":100},
                        {"take_profit":95},{"side":"short"},{"quantity":200},
                        {"symbol":"OTHER"}):
            with self.subTest(changes=changes):
                self.assertFalse(validate_trade(PROPOSAL|changes,DEMO_ACCOUNT,[],[])["valid"])
    def test_account_rules(self):
        for changes in ({"paper":False},{"trading_blocked":True},{"cash":10},
                        {"last_equity":104000},{"last_equity":None}):
            self.assertFalse(validate_trade(PROPOSAL,DEMO_ACCOUNT|changes,[],[])["valid"])
    def test_existing_orders_and_positions(self):
        self.assertFalse(validate_trade(PROPOSAL,DEMO_ACCOUNT,[{"symbol":"AAPL"}],[])["valid"])
        self.assertFalse(validate_trade(PROPOSAL,DEMO_ACCOUNT,[],[{"symbol":"MSFT","side":"buy"}])["valid"])
    def test_cap_reduces_quantity(self):
        p=normalize_proposal(PROPOSAL|{"quantity":250},DEMO_ACCOUNT)
        self.assertEqual(p["quantity"],100)
        self.assertTrue(validate_trade(p,DEMO_ACCOUNT,[],[])["valid"])
    def test_approval_tamper_and_expiry(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"journal.db"
            a=approve(PROPOSAL,path)
            self.assertTrue(check_approval(PROPOSAL,a,path))
            self.assertFalse(check_approval(PROPOSAL|{"quantity":26},a,path))
            a["approved_at"]=(datetime.now(UTC)-timedelta(minutes=6)).isoformat()
            self.assertFalse(check_approval(PROPOSAL,a,path))
    def test_a_hand_made_approval_is_refused(self):
        # Only an approval recorded by the workflow's approval step counts.
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"journal.db"
            forged={"approval_id":"made-up","proposal_hash":fingerprint(PROPOSAL),
                    "approved_at":datetime.now(UTC).isoformat()}
            self.assertFalse(check_approval(PROPOSAL,forged,path))
            with self.assertRaises(ValueError):
                simulate_trade(PROPOSAL,forged,path)
            self.assertEqual(journal.records(path),[])
    def test_replay_never_calls_broker_and_dedupes(self):
        with tempfile.TemporaryDirectory() as tmp, patch("algoninja.execution.gateway._paper_client") as client:
            path=Path(tmp)/"journal.db"
            a=approve(PROPOSAL,path)
            self.assertEqual(simulate_trade(PROPOSAL,a,path)["status"],"simulated_accepted")
            self.assertEqual(simulate_trade(PROPOSAL,a,path)["status"],"already_recorded")
            self.assertEqual(len(journal.records(path)),1)
            with self.assertRaises(ValueError):
                submit_paper_trade(PROPOSAL,a,path)
            client.assert_not_called()
    def test_mock_submission_and_no_retry(self):
        from algoninja.execution import gateway
        p=PROPOSAL|{"mode":"live","last_session":"2026-12-18"}
        order=MagicMock(id="fake-order",filled_qty="0",client_order_id=client_order_id(p))
        order.status.value="accepted"
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(gateway,"_paper_client") as make, \
             patch.object(gateway,"snapshot",return_value=(DEMO_ACCOUNT,[],[])), \
             patch.object(gateway,"_verify_signal"),patch.object(gateway,"_verify_market"), \
             patch.object(gateway,"build_order_request"):
            path=Path(tmp)/"journal.db"
            a=approve(p,path)
            client=make.return_value
            client.submit_order.return_value=order
            client.get_order_by_client_id.return_value=order
            self.assertEqual(submit_paper_trade(p,a,path)["broker_status"],"accepted")
            self.assertEqual(submit_paper_trade(p,a,path)["broker_status"],"accepted")
            client.submit_order.assert_called_once()
    def test_uncertain_submission_never_retries(self):
        from algoninja.execution import gateway
        p=PROPOSAL|{"mode":"live","last_session":"2026-12-18"}
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(gateway,"_paper_client") as make, \
             patch.object(gateway,"snapshot",return_value=(DEMO_ACCOUNT,[],[])), \
             patch.object(gateway,"_verify_signal"),patch.object(gateway,"_verify_market"), \
             patch.object(gateway,"build_order_request"):
            path=Path(tmp)/"journal.db"
            a=approve(p,path)
            make.return_value.submit_order.side_effect=TimeoutError
            make.return_value.get_order_by_client_id.side_effect=TimeoutError
            self.assertEqual(submit_paper_trade(p,a,path)["status"],"unknown")
            self.assertEqual(submit_paper_trade(p,a,path)["status"],"unknown")
            make.return_value.submit_order.assert_called_once()
    def test_retrieval(self):
        self.assertEqual(retrieve("ATR risk sizing")[0]["source"],"atr_risk.md")
        self.assertEqual(retrieve("xyzzyplugh"),[])

if __name__=="__main__":
    unittest.main()


class TestRetrievalSources(unittest.TestCase):
    def test_folder_readme_is_never_a_source(self):
        for query in ("research news replay", "store only original licensed research notes"):
            sources = [d["source"] for d in retrieve(query)]
            self.assertNotIn("README.md", sources)
