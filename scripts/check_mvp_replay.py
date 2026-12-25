"""No credentials or broker needed. Runs the replay through the real workflow:
synthetic strategy, risk gate, human approval interrupt, submit interrupt, simulation, journal.
"""
import asyncio
from pathlib import Path
from pprint import pprint
from tempfile import TemporaryDirectory

from algoninja.storage.trade_journal import records
from algoninja.workflows import runner
from algoninja.workflows.demo_mvp import DEMO_ACCOUNT


async def replay_once():
    started = await runner.start_scan(["AAPL"], "replay", DEMO_ACCOUNT, [], [])
    assert started["pending"]["step"] == "approve", started["values"]["status"]
    proposal = started["pending"]["proposals"][0]
    pprint(proposal["proposal"])
    print("PAUSED: waiting for human approval")

    approved = await runner.resume(started["thread_id"],
                                   {"action": "approve", "proposal_hash": proposal["proposal_hash"]})
    assert approved["pending"]["step"] == "submit"
    print("PAUSED: approved, waiting for the separate submit action")

    done = await runner.resume(started["thread_id"], {"action": "submit"})
    pprint(done["values"]["receipt"])
    return done


def main():
    with TemporaryDirectory() as folder:
        runner.CHECKPOINT_PATH = Path(folder) / "checkpoints.sqlite3"
        runner.JOURNAL_PATH = Path(folder) / "demo.sqlite3"
        done = asyncio.run(replay_once())
        assert done["values"]["status"] == "simulated"
        assert done["values"]["receipt"]["status"] == "simulated_accepted"
        assert len(records(runner.JOURNAL_PATH)) == 1
    print("PASS: synthetic crossover, risk gate, approval interrupt, simulation and journal")


if __name__ == "__main__":
    main()
