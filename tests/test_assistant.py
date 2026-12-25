"""Offline tests for the AI assistant: the knowledge tool, run summary and the UI tab.

No network, no OpenAI, no Alpaca. The agent and the MCP client are replaced with fakes.
"""

import asyncio
import json
from pathlib import Path
from unittest.mock import patch

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import StructuredTool
from pydantic import SecretStr
from streamlit.testing.v1 import AppTest

from algoninja.agents import assistant, trading_strategy
from algoninja.agents.assistant import ask_assistant, summarize_run, tracing_status
from algoninja.agents.trading_strategy import search_strategy_knowledge

APP = Path(__file__).parent.parent / "ui" / "algoninja_app.py"
AAPL_RESULT = {"symbol": "AAPL", "signal": "HOLD", "trend": "bearish", "close": 271.5}


def call_knowledge_tool(query: str) -> ToolMessage:
    """Call the tool the way an agent does, so the artifact is kept."""
    return search_strategy_knowledge.invoke(
        {"name": "search_strategy_knowledge", "args": {"query": query},
         "id": "call-1", "type": "tool_call"}
    )


def fake_run(question: str = "q") -> list:
    """The messages an agent produces when it uses both kinds of tool."""
    return [
        AIMessage(content="", tool_calls=[
            {"name": "analyze_symbol", "args": {"symbol": "AAPL"}, "id": "a1"},
            {"name": "search_strategy_knowledge", "args": {"query": "ATR"}, "id": "k1"},
        ]),
        ToolMessage(content=json.dumps(AAPL_RESULT), tool_call_id="a1", name="analyze_symbol"),
        ToolMessage(content="Source [atr_risk.md]\n...", tool_call_id="k1",
                    name="search_strategy_knowledge",
                    artifact=[{"source": "atr_risk.md", "score": 3, "text": "ATR note"}]),
        AIMessage(content="AAPL is on HOLD. ATR sets the stop [atr_risk.md]."),
    ]


# ---- retrieval tool ---------------------------------------------------------

def test_knowledge_tool_returns_notes_and_keeps_sources():
    reply = call_knowledge_tool("How does ATR affect risk sizing?")
    assert "atr_risk.md" in reply.content
    assert reply.artifact[0]["source"] == "atr_risk.md"


def test_knowledge_tool_reports_when_nothing_matches():
    reply = call_knowledge_tool("xyzzyplugh")
    assert reply.content == "No relevant local evidence found."
    assert reply.artifact == []


def test_knowledge_tool_survives_a_blank_query():
    reply = call_knowledge_tool("   ")
    assert reply.artifact == []
    assert "required" in reply.content


# ---- summarizing a run ------------------------------------------------------

def test_summary_pairs_tool_calls_with_results_and_sources():
    report = summarize_run(fake_run())
    assert report["answer"].startswith("AAPL is on HOLD")
    market, knowledge = report["steps"]
    assert market["tool"] == "analyze_symbol"
    assert market["args"] == {"symbol": "AAPL"}
    assert market["result"] == AAPL_RESULT
    assert knowledge["tool"] == "search_strategy_knowledge"
    assert knowledge["sources"][0]["source"] == "atr_risk.md"


def test_summary_reads_mcp_style_content_blocks():
    blocks = [{"type": "text", "text": json.dumps(AAPL_RESULT)}]
    messages = [
        AIMessage(content="", tool_calls=[{"name": "analyze_symbol", "args": {}, "id": "a1"}]),
        ToolMessage(content=blocks, tool_call_id="a1", name="analyze_symbol"),
        AIMessage(content="done"),
    ]
    assert summarize_run(messages)["steps"][0]["result"] == AAPL_RESULT


def test_summary_reports_a_failed_tool_honestly():
    messages = [
        AIMessage(content="", tool_calls=[{"name": "analyze_symbol", "args": {}, "id": "a1"}]),
        ToolMessage(content="Symbol ZZZ is not in the watchlist.", tool_call_id="a1",
                    name="analyze_symbol", status="error"),
        AIMessage(content="That symbol is not available."),
    ]
    step = summarize_run(messages)["steps"][0]
    assert step["result"] is None
    assert "watchlist" in step["error"]


def test_a_reply_without_tools_has_no_steps():
    report = summarize_run([AIMessage(content="Hello")])
    assert report == {"answer": "Hello", "steps": []}


# ---- asking the agent -------------------------------------------------------

class FakeAgent:
    """Records what it is given and replies like create_agent does."""

    def __init__(self):
        self.payload = None
        self.config = None

    async def ainvoke(self, payload, config=None):
        self.payload, self.config = payload, config
        sent = [HumanMessage(content=m["content"]) for m in payload["messages"]]
        return {"messages": sent + fake_run()}


def test_ask_sends_history_and_returns_only_the_new_steps():
    agent = FakeAgent()
    history = [
        {"role": "user", "content": "first question"},
        {"role": "assistant", "content": "first answer", "steps": [{"tool": "old"}]},
        {"role": "assistant", "content": "The request failed", "error": True},
    ]
    report = asyncio.run(ask_assistant("second question", history, agent=agent))

    sent = agent.payload["messages"]
    assert [m["content"] for m in sent] == ["first question", "first answer", "second question"]
    assert set(sent[0]) == {"role", "content"}  # old tool traces are not resent
    assert len(report["steps"]) == 2
    assert report["answer"].startswith("AAPL is on HOLD")


def test_ask_bounds_the_tool_loop_and_tags_the_trace():
    agent = FakeAgent()
    asyncio.run(ask_assistant("hi", agent=agent))
    assert agent.config["recursion_limit"] == assistant.RECURSION_LIMIT
    assert "streamlit-assistant" in agent.config["tags"]


def test_ask_rejects_a_blank_question():
    try:
        asyncio.run(ask_assistant("   ", agent=FakeAgent()))
    except ValueError:
        return
    raise AssertionError("A blank question should be refused")


def test_tracing_status_never_returns_the_key(monkeypatch):
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "not-a-real-key-123456")
    monkeypatch.setenv("LANGSMITH_PROJECT", "demo")
    status = tracing_status()
    assert status == {"enabled": True, "project": "demo"}
    monkeypatch.delenv("LANGSMITH_API_KEY")
    assert tracing_status()["enabled"] is False


# ---- the agent never gets an order tool -------------------------------------

def test_agent_is_built_with_read_only_tools_only(monkeypatch):
    # Pretend the keys are set, so the test also passes on a machine with no .env.
    for field in ("openai_api_key", "alpaca_api_key", "alpaca_secret_key"):
        monkeypatch.setattr(trading_strategy.settings, field, SecretStr("test-value"))
    monkeypatch.setattr(trading_strategy.settings, "openai_model", "test-model")
    seen = {}

    class FakeMCPClient:
        def __init__(self, servers):
            seen["servers"] = servers

        async def get_tools(self):
            def failing(symbol: str) -> str:
                raise ValueError(f"Symbol {symbol} is not in the watchlist.")

            return [StructuredTool.from_function(
                failing, name="analyze_symbol", description="fake")]

    class ScriptedModel(FakeMessagesListChatModel):
        """Calls the failing tool once, then answers. Accepts bind_tools like a real model."""

        def bind_tools(self, tools, **kwargs):
            seen["bound"] = sorted(getattr(t, "name", "") for t in tools)
            return self

    def fake_llm(model, **options):
        seen["llm_options"] = options
        return ScriptedModel(responses=[
            AIMessage(content="", tool_calls=[
                {"name": "analyze_symbol", "args": {"symbol": "ZZZ"}, "id": "c1"}]),
            AIMessage(content="That tool is unavailable."),
        ])

    # The real create_agent runs here, so a wrong argument shape fails this test.
    with patch.object(trading_strategy, "MultiServerMCPClient", FakeMCPClient), \
         patch.object(trading_strategy, "ChatOpenAI", fake_llm):
        agent = asyncio.run(trading_strategy.build_agent())
        result = asyncio.run(agent.ainvoke({"messages": [("user", "Analyze ZZZ")]}))

    assert seen["bound"] == ["analyze_symbol", "search_strategy_knowledge"]
    # The failing tool came back as an error result and the run carried on to an answer.
    tool_reply = next(m for m in result["messages"] if m.type == "tool")
    assert tool_reply.status == "error"
    assert "ValueError" not in tool_reply.content
    assert result["messages"][-1].content == "That tool is unavailable."
    assert seen["llm_options"]["timeout"] > 0  # an unresponsive model cannot hang the app
    assert list(seen["servers"]) == ["market_analytics"]


def test_agent_code_does_not_import_the_broker():
    for module in (assistant, trading_strategy):
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert "algoninja.execution" not in source
        assert "submit_order" not in source


# ---- the Streamlit tab ------------------------------------------------------

async def fake_ask(question, history=None, agent=None):
    return summarize_run(fake_run())


def open_app() -> AppTest:
    return AppTest.from_file(str(APP), default_timeout=30)


def test_assistant_tab_shows_tool_calls_sources_and_answer():
    with patch.object(assistant, "ask_assistant", fake_ask), \
         patch("algoninja.storage.trade_journal.records", return_value=[]):
        at = open_app().run()
        at.chat_input(key="assistant_input").set_value("Analyze AAPL").run()

    assert not at.exception
    labels = [e.label for e in at.expander]
    assert "Tool call: analyze_symbol" in labels
    assert "Tool call: search_strategy_knowledge" in labels
    assert "Retrieved note: atr_risk.md" in labels
    messages = at.session_state["assistant_messages"]
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert "ATR sets the stop" in messages[1]["content"]


def test_assistant_tab_keeps_history_and_can_be_cleared():
    with patch.object(assistant, "ask_assistant", fake_ask), \
         patch("algoninja.storage.trade_journal.records", return_value=[]):
        at = open_app().run()
        at.chat_input(key="assistant_input").set_value("one").run()
        at.chat_input(key="assistant_input").set_value("two").run()
        assert len(at.session_state["assistant_messages"]) == 4
        clear = next(b for b in at.button if b.label == "Clear conversation")
        clear.click().run()
        assert at.session_state["assistant_messages"] == []


def test_assistant_tab_survives_a_failing_agent():
    async def broken(question, history=None, agent=None):
        raise RuntimeError("boom with a secret-looking detail")

    with patch.object(assistant, "ask_assistant", broken), \
         patch("algoninja.storage.trade_journal.records", return_value=[]):
        at = open_app().run()
        at.chat_input(key="assistant_input").set_value("hello").run()

    assert not at.exception
    saved = at.session_state["assistant_messages"][-1]
    assert saved["error"] is True
    assert "RuntimeError" in saved["content"]
    assert "secret-looking" not in saved["content"]  # only the exception type is shown
