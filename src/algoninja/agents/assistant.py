"""Helpers for the Streamlit AI assistant tab.

The assistant is the existing Trading Strategy Agent: read-only MCP tools plus the
local knowledge search. This module only runs that agent and turns its messages into
something the UI can show. It must never import anything from execution/.
"""

import json
import os

from langchain_core.messages import AIMessage, ToolMessage

from algoninja.agents.trading_strategy import build_agent
from algoninja.failures import AGENT_TIMEOUT_SECONDS, BUILD_TIMEOUT_SECONDS, with_deadline

KNOWLEDGE_TOOL = "search_strategy_knowledge"
MAX_HISTORY_MESSAGES = 10  # keep the prompt small
RECURSION_LIMIT = 15  # bounds the agent's tool loop
NO_ANSWER = "The agent finished without writing an answer. Try rephrasing your question."


def message_text(content) -> str:
    """Return plain text from a message, which may be a string or a list of blocks."""
    if isinstance(content, str):
        return content
    parts = []
    for block in content:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(block["text"])
        elif isinstance(block, str):
            parts.append(block)
    return "\n".join(parts)


def parse_result(content):
    """Return tool output as a dict or list when it is JSON, otherwise as text."""
    text = message_text(content)
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return text
    return parsed if isinstance(parsed, (dict, list)) else text


def summarize_run(messages: list) -> dict:
    """Turn the agent's new messages into {"answer": str, "steps": [...]}.

    Each step is one real tool call: its name, arguments, result or error, and (for
    the knowledge tool) the notes that were retrieved.
    """
    # 1. Index the tool replies by the id of the call they answer.
    replies = {m.tool_call_id: m for m in messages if isinstance(m, ToolMessage)}

    # 2. Walk the model's tool calls in order and pair each with its reply.
    steps = []
    for message in messages:
        if not isinstance(message, AIMessage):
            continue
        for call in message.tool_calls:
            reply = replies.get(call["id"])
            step = {"tool": call["name"], "args": call["args"],
                    "result": None, "error": None, "sources": []}
            if reply is None:
                step["error"] = "No result was returned."
            elif reply.status == "error":
                step["error"] = message_text(reply.content)
            else:
                step["result"] = parse_result(reply.content)
                if call["name"] == KNOWLEDGE_TOOL:
                    step["sources"] = reply.artifact or []
            steps.append(step)

    # 3. The answer is the last model message that did not ask for a tool.
    answer = ""
    for message in reversed(messages):
        if isinstance(message, AIMessage) and not message.tool_calls:
            answer = message_text(message.content)
            break

    return {"answer": answer, "steps": steps}


def tracing_status() -> dict:
    """Say whether LangSmith tracing is on. Never returns the key itself."""
    enabled = (os.environ.get("LANGSMITH_TRACING", "").lower() == "true"
               and bool(os.environ.get("LANGSMITH_API_KEY")))
    return {"enabled": enabled, "project": os.environ.get("LANGSMITH_PROJECT", "default")}


async def ask_assistant(question: str, history: list[dict] | None = None, agent=None) -> dict:
    """Ask the Trading Strategy Agent one question, with earlier turns for context.

    history items look like {"role": "user" | "assistant", "content": str}. Items marked
    "error" are skipped. Pass `agent` only in tests.
    """
    question = question.strip()
    if not question:
        raise ValueError("Question required")

    # 1. Earlier turns: text only, no old tool traces, newest few only.
    messages = [{"role": m["role"], "content": m["content"]}
                for m in (history or []) if not m.get("error")]
    messages = messages[-MAX_HISTORY_MESSAGES:]
    while messages and messages[0]["role"] != "user":
        messages.pop(0)  # a conversation should start with the user
    messages.append({"role": "user", "content": question})

    # 2. Run the real agent. The run_name and tag make the LangSmith trace easy to find.
    #    Both steps have a time limit, so an unresponsive service cannot freeze the app.
    #    build_agent() also raises MissingCredentials if a key is not configured.
    if agent is None:
        agent = await with_deadline(
            build_agent(), BUILD_TIMEOUT_SECONDS, "Starting the market-data tools"
        )
    result = await with_deadline(
        agent.ainvoke(
            {"messages": messages},
            config={"recursion_limit": RECURSION_LIMIT, "run_name": "ai_assistant",
                    "tags": ["streamlit-assistant"]},
        ),
        AGENT_TIMEOUT_SECONDS,
        "The assistant",
    )

    # 3. The result repeats our input first. Summarize only what the agent added.
    report = summarize_run(result["messages"][len(messages):])
    if not report["answer"].strip():
        report["answer"] = NO_ANSWER
    return report
