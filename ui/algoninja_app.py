"""Run from repository root: uv run streamlit run ui/algoninja_app.py"""
import asyncio
import uuid
from pathlib import Path

import streamlit as st

from algoninja.agents.assistant import KNOWLEDGE_TOOL, ask_assistant, tracing_status
from algoninja.execution.approval import approve, check_approval, fingerprint
from algoninja.execution.gateway import _paper_client, reconcile, snapshot, submit_paper_trade
from algoninja.execution.trade_validator import WATCHLIST, normalize_proposal, validate_trade
from algoninja.rag.knowledge import answer_question
from algoninja.storage import trade_journal as journal
from algoninja.workflows.demo_mvp import DEMO_ACCOUNT, replay_scan, simulate_trade

LOGO = Path(__file__).parent / "assets" / "algoninja_logo.png"
st.set_page_config(page_title="AlgoNinja.ai", page_icon=str(LOGO), layout="wide")
st.sidebar.image(str(LOGO), alt="The Algo Ninjas logo: a ninja holding a green and red candlestick")
st.title("AlgoNinja.ai")
st.caption("Research-grounded agentic trading desk • Educational paper trading only")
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
            st.error(f"Broker read failed: {type(exc).__name__}")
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

async def run_workflow(symbols, mode, equity=None):
    from algoninja.workflows.state import create_initial_state
    from algoninja.workflows.trading_workflow import build_trading_workflow
    state=create_initial_state(symbols)
    state.update(mode=mode, account_equity=equity)
    return await build_trading_workflow().ainvoke(state)

with scan_tab:
    symbols=st.multiselect("Watchlist", WATCHLIST, default=["AAPL","MSFT","NVDA","SPY","QQQ"],
                           disabled=mode=="replay")
    if st.button("Run synthetic replay" if mode=="replay" else "Scan market",
                 disabled=mode=="live" and (not account or not symbols), type="primary"):
        for key in ("scan","approval","receipt"):
            st.session_state.pop(key,None)
        try:
            with st.spinner("Analyzing completed bars and researching candidates…"):
                if mode=="replay":
                    result=replay_scan()
                else:
                    a,p,o=snapshot(_paper_client())
                    st.session_state.update(account=a,positions=p,orders=o)
                    result=asyncio.run(run_workflow(symbols,"scan",a["equity"]))
                    lookup={r["symbol"]:r for r in result["strategy_results"]}
                    normalized=[]
                    for raw in result["trade_proposals"]:
                        try:
                            source=lookup[raw["symbol"]]
                            if source.get("signal")!="BUY" or not source.get("last_session"):
                                raise ValueError("Missing BUY evidence or session")
                            proposal=normalize_proposal(raw,a)
                            proposal.update(mode="live",last_session=str(source["last_session"]))
                            normalized.append(proposal)
                        except (ValueError,KeyError,TypeError):
                            result["errors"].append("Invalid trade proposal; rescan required")
                    result["trade_proposals"]=normalized
                st.session_state["scan"]=result
        except Exception as exc:
            st.error(f"Scan failed: {type(exc).__name__}")
    result=st.session_state.get("scan")
    if result:
        st.subheader("Strategy results")
        st.dataframe(result["strategy_results"], use_container_width=True)
        for error in result.get("errors",[]):
            st.warning(str(error))
        for symbol, report in result.get("research_reports",{}).items():
            with st.expander(f"{symbol} research"):
                st.markdown(report)
        proposals=result.get("trade_proposals",[])
        if not proposals:
            st.info("No fresh qualified BUY setup. No order proposed.")
        for proposal in proposals:
            st.subheader(f"{proposal['symbol']} · {'Synthetic' if mode=='replay' else 'Paper'} proposal")
            pid=fingerprint(proposal)
            st.json(proposal)
            # Use latest stored account; gateway rechecks actual broker after approval.
            validation=validate_trade(proposal,st.session_state["account"],
                st.session_state["positions"],st.session_state["orders"])
            st.json(validation)
            if st.button("Approve exact proposal", key="approve-"+pid,disabled=not validation["valid"]):
                st.session_state["approval"]=approve(proposal)
            approved=check_approval(proposal,st.session_state.get("approval") or {})
            if approved:
                st.success("Approved for five minutes. Submit is a separate action.")
                if st.button("Simulate order" if mode=="replay" else "Submit Alpaca PAPER order",
                             key="submit-"+pid, type="primary",disabled=not validation["valid"]):
                    approval=st.session_state.pop("approval")
                    try:
                        receipt=(simulate_trade(proposal,approval) if mode=="replay"
                                 else submit_paper_trade(proposal,approval))
                        st.session_state["receipt"]=receipt
                    except ValueError as exc:
                        st.error(str(exc))
                    except Exception as exc:
                        st.error(f"Execution failed: {type(exc).__name__}. Check journal / broker before retry.")
            if st.button("Reject / clear approval",key="reject-"+pid):
                st.session_state.pop("approval",None)
                st.rerun()
        if st.session_state.get("receipt"):
            st.json(st.session_state["receipt"])
            st.caption("Submission status is not proof of fill.")
with research_tab:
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
            st.error(f"Research failed: {type(exc).__name__}")
    for sym,report in st.session_state.get("report",{}).get("research_reports",{}).items():
        st.subheader(sym)
        st.markdown(report)
    for error in st.session_state.get("report",{}).get("errors",[]):
        st.warning(str(error))
with assistant_tab:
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
                message=f"The assistant request failed ({type(exc).__name__}). Nothing was changed."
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
            st.error(f"Knowledge request failed: {type(exc).__name__}")
    if qa:=st.session_state.get("qa"):
        st.write(qa["answer"])
        for doc in qa["sources"]:
            with st.expander(doc["source"]):
                st.text(doc["text"])
with history_tab:
    rows=journal.records()
    shown=[r for r in rows if r["mode"]==mode]
    st.dataframe(shown,use_container_width=True)
    if mode=="live" and shown:
        cid=st.selectbox("Order to reconcile",[r["client_id"] for r in shown])
        if st.button("Check broker status"):
            try:
                st.json(reconcile(cid))
            except Exception as exc:
                st.error(f"Reconciliation failed: {type(exc).__name__}")
