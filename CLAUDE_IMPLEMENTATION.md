# Implementation notes

How the MVP fits together, where each safety rule is enforced, and what is not built.
For requirements see `docs/BRD.md`; for the demo script see `docs/MVP_DEMO.md`.

## The four flows

| Flow | Entry point | What runs | Real services |
|---|---|---|---|
| **Offline replay** | Streamlit "Demo replay", `workflows/demo_mvp.py` | Synthetic bars, the real EMA strategy, normalization, validation, approval, simulated order, journal | None |
| **Live scan** | Streamlit "Live data / paper broker", `workflows/trading_workflow.py` | Strategy agent (MCP) then research agent then proposal node, validation, approval, `execution/gateway.py` | Alpaca (paper), OpenAI, Tavily |
| **Research** | "Market intelligence" tab (same graph, `research` mode) | Deep Agents supervisor and researcher with Tavily search | OpenAI, Tavily |
| **AI assistant** | "AI assistant" tab, `agents/assistant.py` | The Trading Strategy Agent with `analyze_symbol` (MCP) and `search_strategy_knowledge` | OpenAI, Alpaca market data (read-only) |

## Where the rules are enforced

- **LLMs never size or gate a trade.** `strategies/ema_momentum.py` computes the signal and proposal; `execution/trade_validator.py` normalizes (rounds prices, reduces quantity to the 1% risk and 10% position caps) and validates (long-only, watchlist, paper account, cash and buying power, 3% drawdown stop, no existing position or buy order).
- **No agent can place an order.** Agents get only `analyze_symbol` (read-only MCP server), `search_strategy_knowledge` and the news search. Only `execution/gateway.py` calls `submit_order`, and the assistant and strategy-agent modules do not import `algoninja.execution` (a test checks this).
- **Approval is exact and short-lived.** `execution/approval.py` hashes the normalized proposal; any change, or more than five minutes, invalidates it.
- **The gateway rechecks everything after approval:** fresh account, positions and orders; the strategy signal is recomputed and must match; the market must be open; the quote must be fresh and inside the stop/target bracket; approval is checked again right before submitting.
- **No double submission.** The client order ID is deterministic. `storage/trade_journal.py` claims it atomically before the broker call; a repeat only reconciles. An uncertain submission is recorded as `unknown` and reconciled, never retried.
- **Replay cannot reach the broker.** `demo_mvp.simulate_trade` only writes to the journal (mode `replay`); `gateway.submit_paper_trade` refuses anything that is not mode `live`.
- **Fail closed.** Bad, stale or missing bar data, account data or quotes produce an error and no proposal.
- **Secrets** stay in `.env` (`SecretStr`). Errors shown to users carry only the exception type.
- **Bounded loops.** The assistant's tool loop has a recursion limit, the research prompt caps searches, and the knowledge search returns at most five notes.

## Tests and checks

- `uv run pytest` runs offline (broker, OpenAI, Tavily and MCP are faked).
- `scripts/check_*.py` are live, read-only checks (they place no orders).
- `uv run python evals/mvp_retrieval.py` scores retrieval on three questions.

## Known limits

- Live order submission only works while the regular market is open; the demo runs on a Sunday, so live mode shows the last completed daily bars and the replay shows the order flow.
- Retrieval is keyword overlap over three notes, not a vector store.
- Performance Analyst and the `review` mode are not built; DeepEval and precision@k are not run.
- Research output is LLM-written from web results and is shown as unverified evidence.
