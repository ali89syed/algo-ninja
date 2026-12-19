from algoninja.workflows.state import create_initial_state


def test_initial_state_keeps_symbols_and_mode():
    state = create_initial_state(["AAPL", "NVDA"], mode="research")
    assert state["symbols"] == ["AAPL", "NVDA"]
    assert state["mode"] == "research"


def test_initial_state_defaults_to_scan_and_pending():
    state = create_initial_state(["AAPL"])
    assert state["mode"] == "scan"
    assert state["status"] == "pending"


def test_initial_state_results_start_empty():
    state = create_initial_state(["AAPL"])
    assert state["strategy_results"] == []
    assert state["candidates"] == []
    assert state["trade_proposals"] == []
    assert state["errors"] == []
    assert state["research_reports"] == {}


def test_each_state_gets_its_own_lists():
    first = create_initial_state(["AAPL"])
    second = create_initial_state(["MSFT"])
    first["errors"].append("boom")
    assert second["errors"] == []


def test_trade_proposal_node_records_an_error_without_equity():
    from algoninja.workflows.nodes import trade_proposal_node

    state = create_initial_state(["AAPL"])
    state["candidates"] = ["AAPL"]
    state["account_equity"] = None
    result = trade_proposal_node(state)
    assert result["trade_proposals"] == []
    assert any("equity" in error.lower() for error in result["errors"])
