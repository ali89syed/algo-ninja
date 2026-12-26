"""Run from repository root: uv run streamlit run ui/algoninja_app.py"""
import asyncio
import uuid
from pathlib import Path

import streamlit as st

from algoninja.agents.assistant import KNOWLEDGE_TOOL, ask_assistant, tracing_status
from algoninja.agents.performance_analyst import review_performance
from algoninja.config import settings
from algoninja.execution.gateway import _paper_client, reconcile, snapshot
from algoninja.execution.trade_validator import WATCHLIST
from algoninja.failures import PUBLIC_DEMO_MESSAGE, explain_failure, service_status
from algoninja.rag.knowledge import answer_question
from algoninja.storage import trade_journal as journal
from algoninja.workflows import runner
from algoninja.workflows.demo_mvp import DEMO_ACCOUNT

# The UI never approves or submits by itself. The risk gate, the human approval and the
# execution are steps of the LangGraph workflow; buttons here only answer its interrupts.

LOGO = Path(__file__).parent / "assets" / "algoninja_logo.png"
st.set_page_config(page_title="AlgoNinja.ai", page_icon=str(LOGO), layout="wide")
st.sidebar.image(str(LOGO), alt="The Algo Ninjas logo: a ninja holding a green and red candlestick")


def show_failure(action, error, hint=""):
    """Show a plain-language error. The raw message is never shown, only the type."""
    st.error(f"{action}: {explain_failure(error)} {hint}".strip())
    st.caption(f"Technical detail: {type(error).__name__}")


# PUBLIC_DEMO=true (a public server): replay only. The backend refuses live work as well;
# this just keeps the controls out of sight.
PUBLIC_DEMO = settings.public_demo
if not PUBLIC_DEMO:
    with st.sidebar.expander("Service status"):
        for name, ready in service_status().items():
            st.write(f"{'🟢' if ready else '🔴'} {name}: "
                     f"{'configured' if ready else 'not configured'}")
        st.caption("Demo replay needs none of these.")
st.title("AlgoNinja.ai")
st.caption("Research-grounded agentic trading desk • Educational paper trading only")
if PUBLIC_DEMO:
    st.info(PUBLIC_DEMO_MESSAGE + " Run the app locally with your own keys for the live features.")
    mode = "replay"
else:
    mode = st.sidebar.radio("Mode", ["replay","live"], format_func=lambda x:
                            "Demo replay (offline)" if x=="replay" else "Live data / paper broker")
if st.session_state.get("mode") != mode:
    for key in ("scan","account","positions","orders","approval","receipt","qa","report"):
        st.session_state.pop(key,None)
    st.session_state["mode"] = mode
if mode=="replay":
    st.session_state.update(account=DEMO_ACCOUNT, positions=[], orders=[])
else:
    st.warning("Live market data; orders require explicit approval and regular market hours. No real-money path.")
    if st.sidebar.button("Refresh paper account"):
        try:
            a,p,o = snapshot(_paper_client())
            st.session_state.update(account=a,positions=p,orders=o)
        except Exception as exc:
            for key in ("account","positions","orders","approval"):
                st.session_state.pop(key,None)
            show_failure("Could not read the paper account", exc, "Demo replay still works offline.")
account=st.session_state.get("account")
if account:
    for col,k,label in zip(st.columns(3),("equity","cash","buying_power"),
                           ("Equity","Cash","Buying power")):
        col.metric(label,f"${account[k]:,.2f}")
    st.caption(f"Open positions: {len(st.session_state['positions'])} · Open orders: {len(st.session_state['orders'])}")
scan_tab, research_tab, assistant_tab, knowledge_tab, history_tab=st.tabs(
    ["Market scan","Market intelligence","AI assistant","Strategy knowledge","Trade journal"])

ASSISTANT_SUGGESTIONS = {
    "How does ATR affect risk sizing?": "How does ATR affect risk sizing?",
    "Analyze AAPL": "Analyze AAPL with the EMA 20/50 strategy and explain the result.",
    "Signal plus strategy limits": ("What is NVDA's EMA 20/50 signal today, and what are the "
                                    "limits of this strategy?"),
}

def show_assistant_steps(steps):
    """Show each real tool call, its arguments and what came back, in expanders."""
    for step in steps:
        with st.expander(f"Tool call: {step['tool']}", icon=":material/build:"):
            st.caption("Arguments")
            st.json(step["args"])
            if step["error"]:
                st.error(step["error"])
            elif step["tool"] != KNOWLEDGE_TOOL:
                st.caption("Result")
                if isinstance(step["result"], (dict, list)):
                    st.json(step["result"])
                else:
                    st.text(step["result"])
        for source in step["sources"]:
            with st.expander(f"Retrieved note: {source['source']}", icon=":material/description:"):
                st.caption(f"Keyword match score: {source['score']}")
                st.text(source["text"])

async def run_workflow(symbols, mode):
    """Research mode only: it never pauses, so it needs no checkpointer."""
    from algoninja.workflows.state import create_initial_state
    from algoninja.workflows.trading_workflow import build_trading_workflow
    return await build_trading_workflow().ainvoke(create_initial_state(symbols, mode=mode))

def answer_workflow(decision):
    """Resume the paused scan with the person's decision, then redraw."""
    try:
        st.session_state["scan"]=asyncio.run(
            runner.resume(st.session_state["scan"]["thread_id"], decision))
    except ValueError as exc:
        st.session_state["scan_notice"]=str(exc)  # our own refusal, safe to show
    except Exception as exc:
        st.session_state["scan_notice"]=(f"{explain_failure(exc)} (error type: "
                                         f"{type(exc).__name__}). Check the journal before retrying.")
    st.rerun()

FINAL_MESSAGES = {
    "rejected": ("info", "Rejected. No order was sent."),
    "cancelled": ("info", "Submission cancelled. No order was sent."),
    "approval_expired": ("error", "The approval expired before submission. Scan again."),
    "execution_refused": ("error", "The gateway refused the order. See the reason above."),
    "execution_failed": ("error", "Execution failed. Check the journal and the broker."),
    "risk_rejected": ("info", "No proposal passed the deterministic risk gate. No order proposed."),
}

with scan_tab:
    symbols=st.multiselect("Watchlist", WATCHLIST, default=["AAPL","MSFT","NVDA","SPY","QQQ"],
                           disabled=mode=="replay")
    if st.button("Run synthetic replay" if mode=="replay" else "Scan market",
                 disabled=mode=="live" and (not account or not symbols), type="primary"):
        for key in ("scan","scan_notice"):
            st.session_state.pop(key,None)
        try:
            with st.spinner("Analyzing completed bars and researching candidates…"):
                if mode=="replay":
                    a,p,o=DEMO_ACCOUNT,[],[]
                else:
                    a,p,o=snapshot(_paper_client())  # fresh account for the risk gate
                    st.session_state.update(account=a,positions=p,orders=o)
                st.session_state["scan"]=asyncio.run(
                    runner.start_scan(["AAPL"] if mode=="replay" else symbols, mode, a, p, o))
        except Exception as exc:
            show_failure("Scan failed", exc, "Demo replay still works offline.")
    if notice:=st.session_state.pop("scan_notice",None):
        st.error(notice)
    run=st.session_state.get("scan")
    if run:
        result, pending = run["values"], run["pending"]
        status=result.get("status")
        st.caption(f"Workflow run {run['thread_id'][:8]} · status: {status} · "
                   "checkpointed, so it survives a page reload")
        if status=="scan_failed":
            st.error("The scan could not run, so this is NOT a 'no signal' result. "
                     "Nothing was analyzed and no order was proposed.")
        elif status=="scan_incomplete":
            st.warning("Some symbols could not be analyzed. Results below are partial.")
        if result.get("strategy_results"):
            st.subheader("Strategy results")
            st.dataframe(result["strategy_results"], width="stretch")
        for error in result.get("errors",[]):
            st.warning(str(error))
        for symbol, report in result.get("research_reports",{}).items():
            with st.expander(f"{symbol} research"):
                st.markdown(report)
        for item in result.get("rejected_proposals",[]):
            with st.expander(f"Risk gate refused {item['proposal'].get('symbol')}",
                             icon=":material/block:"):
                st.write("; ".join(item["errors"]))
                st.json(item["proposal"])
        label="Synthetic" if mode=="replay" else "Paper"
        if pending and pending["step"]=="approve":
            st.subheader("Human approval required")
            st.caption("These proposals passed the deterministic risk gate. Approving binds "
                       "the approval to the exact proposal for five minutes.")
            for item in pending["proposals"]:
                proposal, pid = item["proposal"], item["proposal_hash"]
                st.markdown(f"**{proposal['symbol']} · {label} proposal**")
                st.json(proposal)
                if st.button("Approve exact proposal", key="approve-"+pid):
                    answer_workflow({"action":"approve","proposal_hash":pid})
            if st.button("Reject", key="reject-"+run["thread_id"]):
                answer_workflow({"action":"reject"})
        elif pending and pending["step"]=="submit":
            st.success("Approved for five minutes. Submit is a separate action.")
            st.json(result["selected_proposal"])
            if st.button("Simulate order" if mode=="replay" else "Submit Alpaca PAPER order",
                         key="submit-"+pending["proposal_hash"], type="primary"):
                with st.spinner("The gateway is rechecking and submitting…"):
                    answer_workflow({"action":"submit"})
            if st.button("Cancel", key="cancel-"+pending["proposal_hash"]):
                answer_workflow({"action":"cancel"})
        elif status in FINAL_MESSAGES:
            kind, text = FINAL_MESSAGES[status]
            getattr(st, kind)(text)
        elif not result.get("receipt") and status!="scan_failed":
            st.info("No fresh qualified BUY setup. No order proposed.")
        if result.get("receipt"):
            st.json(result["receipt"])
            if result["receipt"].get("journal_warning"):
                st.warning(result["receipt"]["journal_warning"])
            st.caption("Submission status is not proof of fill.")
with research_tab:
    if PUBLIC_DEMO:
        st.info(PUBLIC_DEMO_MESSAGE)
    else:
        # Real LLM agents and live news search. Read-only, so it works in both modes.
        st.caption("Runs the Deep Research agent (OpenAI + Tavily web search). Read-only; no orders. "
                   "It can take a minute.")
        symbol=st.selectbox("Research symbol",WATCHLIST)
        if st.button("Research recent catalysts"):
            st.session_state.pop("report",None)
            try:
                with st.spinner("Deep Research agent gathering evidence…"):
                    st.session_state["report"]=asyncio.run(run_workflow([symbol],"research"))
            except Exception as exc:
                show_failure("Research failed", exc)
        for sym,report in st.session_state.get("report",{}).get("research_reports",{}).items():
            st.subheader(sym)
            st.markdown(report)
        for error in st.session_state.get("report",{}).get("errors",[]):
            st.warning(str(error))
with assistant_tab:
    if PUBLIC_DEMO:
        st.info(PUBLIC_DEMO_MESSAGE)
    else:
        # Real LLM, real read-only tools (Market Analytics MCP + local notes). It works in
        # both modes and never sees an order tool. Replay and trading stay on the other tabs.
        st.caption("Trading Strategy Agent: it chooses its own tools. Read-only; it cannot place orders.")
        tracing=tracing_status()
        if tracing["enabled"]:
            st.caption(f"LangSmith tracing is on (project: {tracing['project']}).")
        else:
            st.caption("LangSmith tracing is off.")
        chat=st.session_state.setdefault("assistant_messages",[])
        st.button("Clear conversation",icon=":material/delete:",disabled=not chat,
                  on_click=lambda: st.session_state.update(assistant_messages=[]))
        for msg in chat:
            with st.chat_message(msg["role"]):
                if msg.get("steps"):
                    show_assistant_steps(msg["steps"])
                st.markdown(msg["content"])
        prompt=st.chat_input("Ask about a symbol, the strategy or risk sizing",key="assistant_input",
                             submit_mode="disable")
        if not chat:
            suggestions=st.empty()
            picked=suggestions.pills("Try asking",list(ASSISTANT_SUGGESTIONS),key="assistant_pick",
                                     label_visibility="collapsed")
            if picked and not prompt:
                prompt=ASSISTANT_SUGGESTIONS[picked]
            if prompt:
                suggestions.empty()  # hide the pills while the answer is generated
        if prompt:
            history=list(chat)  # earlier turns only; the new question is added by ask_assistant
            chat.append({"id":uuid.uuid4().hex,"role":"user","content":prompt})
            with st.chat_message("user"):
                st.markdown(prompt)
            with st.chat_message("assistant"):
                try:
                    with st.spinner("The agent is choosing tools and reasoning…"):
                        report=asyncio.run(ask_assistant(prompt,history))
                    show_assistant_steps(report["steps"])
                    st.markdown(report["answer"])
                    chat.append({"id":uuid.uuid4().hex,"role":"assistant",
                                 "content":report["answer"],"steps":report["steps"]})
                except Exception as exc:
                    message=(f"The assistant request failed: {explain_failure(exc)} "
                             f"(error type: {type(exc).__name__})")
                    st.error(message)
                    chat.append({"id":uuid.uuid4().hex,"role":"assistant","content":message,
                                 "error":True})
            st.rerun()
with knowledge_tab:
    question=st.text_input("Ask about the strategy", "How does ATR affect risk sizing?")
    if st.button("Retrieve strategy evidence",disabled=not question.strip()):
        st.session_state.pop("qa",None)
        try:
            st.session_state["qa"]=answer_question(question,generate=mode=="live")
        except Exception as exc:
            show_failure("Knowledge request failed", exc)
    if qa:=st.session_state.get("qa"):
        st.write(qa["answer"])
        for doc in qa["sources"]:
            with st.expander(doc["source"]):
                st.text(doc["text"])
with history_tab:
    rows=journal.records()
    shown=[r for r in rows if r["mode"]==mode]
    st.dataframe(shown,width="stretch")
    st.subheader("Performance review")
    st.caption("Deterministic Performance Analyst over the journal. Realized P&L counts only "
               "reconciled, closed live trades.")
    review=review_performance(shown)
    cols=st.columns(3)
    cols[0].metric("Journal records", review["total_records"])
    planned=review["planned"].get(mode)
    cols[1].metric("Planned risk", f"${planned['total_planned_risk']:,.2f}" if planned else "–")
    realized=review["realized"]
    cols[2].metric("Realized P&L", f"${realized['total_pnl']:,.2f}" if realized else "Unavailable")
    if realized:
        st.json(realized)
    if review["needs_reconciliation"]:
        st.warning(f"{len(review['needs_reconciliation'])} live order(s) need reconciliation.")
    for note in review["notes"]:
        st.caption(note)
    if mode=="live" and shown:
        cid=st.selectbox("Order to reconcile",[r["client_id"] for r in shown])
        if st.button("Check broker status"):
            try:
                st.json(reconcile(cid))
            except Exception as exc:
                show_failure("Reconciliation failed", exc, "Check Alpaca manually; do not resubmit.")
