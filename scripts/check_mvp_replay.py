"""No credentials or broker needed. Uses the existing strategy, approval and journal."""
from pathlib import Path
from tempfile import TemporaryDirectory
from pprint import pprint
from algoninja.execution.approval import approve
from algoninja.workflows.demo_mvp import replay_scan, simulate_trade
from algoninja.storage.trade_journal import records

def main():
    result = replay_scan()
    pprint(result)
    p=result["trade_proposals"][0]
    with TemporaryDirectory() as folder:
        path=Path(folder)/"demo.sqlite3"
        outcome=simulate_trade(p,approve(p),path)
        pprint(outcome)
        assert outcome["status"]=="simulated_accepted"
        assert len(records(path))==1
    print("PASS: Synthetic crossover, risk, approval, simulation and journal")

if __name__=="__main__":
    main()
