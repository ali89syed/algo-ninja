from langgraph.graph import END

from algoninja.workflows.state import create_initial_state
from algoninja.workflows.trading_workflow import (
    route_entry,
    route_after_strategy,
    route_after_research,
)

state = create_initial_state(["AAPL", "NVDA"])

assert route_entry(state) == "strategy"
print("PASS: Scan routing")

assert route_after_strategy(state) == END
print("PASS: No candidates routing")

state["candidates"] = ["NVDA"]

assert route_after_strategy(state) == "research"
print("PASS: Candidate research routing")

assert route_after_research(state) == "proposal"
print("PASS: Trade proposal routing")

state["mode"] = "research"

assert route_entry(state) == "research"
print("PASS: Research mode routing")

assert route_after_research(state) == END
print("PASS: Research-only workflow")

print("\nALL ROUTING TESTS PASSED")