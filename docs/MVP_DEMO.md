# Demo script (5–7 minutes)

1. Launch from repo root: uv run streamlit run ui/algoninja_app.py.
2. Start in demo replay. Explain offline synthetic bars, actual EMA strategy,
   risk/position cap, sources from the computed signal. Show BUY proposal.
3. Show exact proposal approval and simulate order. Show simulated_accepted and
   journal entry. Emphasize no broker call and no fill; replay is not backtesting.
4. Switch to live data / paper broker and refresh account. Scan a small watchlist.
   Explain that HOLD/no candidates is legitimate; no fabricated signals.
5. Use Market intelligence for one ticker. This invokes the existing LangGraph
   research path, Deep Agents supervisor and researcher with Tavily; inspect
   sources and uncertainty. Do not present research as independently verified.
6. Ask a question in Strategy knowledge: "How does ATR affect risk sizing?"
   Show retrieved project notes and grounded answer with local filenames.
7. Show tests and LangSmith trace (if configured) for a live agent run. Explain:
   agents gather/analyze, deterministic code sizes/gates, user approves, broker
   submits only verified paper orders; market closed on Sunday.

If live services are unavailable, replay still demonstrates strategy, approval
and journal. Show saved traces from a prior successful live run, labeled as such.
Do not submit orders just to make the demo appear successful.

Architecture: UI -> existing LangGraph -> strategy agent -> read-only MCP -> Alpaca
market data; candidate -> Deep Research -> proposal -> risk validation -> approval
-> paper-only execution gateway -> local SQLite journal. Retrieval Q&A is an
independent read-only flow. Replay does not invoke live graph or broker.
