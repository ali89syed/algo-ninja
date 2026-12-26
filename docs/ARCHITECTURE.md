# AlgoNinja.ai — Technical Design (as built)

This document describes the system as it is implemented. Items that were planned but are not
built are listed at the end under **Not built**.

## Runtime

One Python 3.12 application (a modular monolith under `src/algoninja/`), managed with uv.
Stack: LangGraph (workflow, interrupts, SQLite checkpointer), LangChain `create_agent`, Deep
Agents, MCP (FastMCP over stdio, `langchain-mcp-adapters`), Pydantic, pandas, Alpaca SDK
(paper trading, IEX data), Tavily, OpenAI, SQLite, Streamlit and LangSmith. No microservices.

## Responsibilities

| Role | Implementation | Intelligence and tools | Output |
|---|---|---|---|
| Workflow router | `workflows/trading_workflow.py` | Deterministic routing on `mode` (`scan`, `research`, `review`) and `run_mode` (`live`, `replay`) | Graph transition |
| Trading Strategy Agent | `agents/trading_strategy.py` | LLM with two read-only tools: `analyze_symbol` (MCP) and `search_strategy_knowledge` (local notes) | Strategy results per symbol |
| Market Research Agent | `agents/market_research.py` | Deep Agents supervisor + `market-researcher` subagent with Tavily news search | Cited research report |
| AI assistant | `agents/assistant.py` | Runs the Trading Strategy Agent for chat and summarizes its tool calls | Answer + tool trace |
| Risk gate (not an agent) | `workflows/gated_nodes.py` → `execution/trade_validator.py` | Normalizes and validates every proposal: 1% risk, 10% cap by reducing quantity, 3% drawdown stop, one position/order per symbol | Valid and rejected proposals |
| Human approval (not an agent) | `workflows/gated_nodes.py` → `execution/approval.py` | LangGraph `interrupt()`; approval bound to the proposal hash, recorded in the journal, expires after 5 minutes | Recorded approval |
| Execution gateway (not an agent) | `execution/gateway.py` | Rechecks approval, account, signal, market hours and quote; deterministic client order ID; atomic journal claim; reconciles ambiguous results | Broker status |
| Performance Analyst (not an LLM) | `agents/performance_analyst.py` | Deterministic metrics from the SQLite journal | Performance report |

Agents only ever see `analyze_symbol`, `search_strategy_knowledge` and the news search. No
agent module imports `algoninja.execution`, and only `workflows/gated_nodes.py` may call
`approve`, `submit_paper_trade` or `simulate_trade` (both are checked by tests).

## Graph

```mermaid
flowchart TD
    START([Start]) -->|scan, live| S[strategy<br/>Trading Strategy Agent + MCP]
    START -->|scan, replay| RS[replay_strategy<br/>synthetic candles, no APIs]
    START -->|research| R[research<br/>Market Research Agent]
    START -->|review| PA[performance<br/>Performance Analyst]
    S -->|BUY candidates| R
    S -->|none| END([End])
    R -->|scan| P[proposal<br/>deterministic sizing]
    R -->|research only| END
    RS --> P
    P --> G[risk_gate<br/>normalize + validate]
    G -->|nothing passed| END
    G -->|passed| H[["human_approval<br/>interrupt: approve / reject"]]
    H -->|rejected| END
    H -->|recorded approval| E[["execution<br/>interrupt: submit / cancel"]]
    E -->|replay| SIM[simulate_trade]
    E -->|live| GW[paper gateway → Alpaca]
    SIM --> END
    GW --> END
    PA --> END
```

The two double-bordered nodes pause the graph with `interrupt()`. A graph that can reach them
is compiled with a checkpointer: `workflows/runner.py` opens an `AsyncSqliteSaver` on
`data/runtime/workflow_checkpoints.sqlite3` for each call, so a paused run (keyed by thread
id) survives Streamlit reruns and restarts. The UI's buttons only answer the pending interrupt
through `runner.resume()`, which refuses a decision when nothing is waiting or when the action
does not belong to the waiting step (a stale "submit" cannot skip approval).

Research and review never pause, so they can run without a checkpointer. Replay uses the same
risk gate, approval and execution steps as live trading; its execution step only simulates,
and the gateway refuses any proposal whose `mode` is not `live`.

## State

`workflows/state.py` defines `TradingState`: `mode`, `run_mode`, `symbols`,
`strategy_results`, `candidates`, `research_reports`, `trade_proposals` (after the gate: valid
only), `rejected_proposals` (with reasons), `account`, `positions`, `open_orders`, `approval`,
`selected_proposal`, `receipt`, `performance_report`, `errors`, `status` and
`account_equity`. State holds plain JSON-like values so the checkpointer can save it.

## Approval binding

1. `risk_gate` normalizes a proposal (rounding, quantity reduced to the caps) and adds `mode`
   and `last_session`.
2. `human_approval` shows the proposals with their SHA-256 fingerprints and waits.
3. On approve, the decision must name one shown fingerprint; `approve()` records
   `{approval_id, proposal_hash, approved_at}` in the journal's `approvals` table.
4. `execution` waits again for the separate submit action, then `check_approval()` requires
   the recorded approval, the same hash and an age of at most 5 minutes. The gateway checks it
   again after its network reads. A hand-made approval dictionary is refused.

## Performance Analyst

`review_performance(rows)` reads journal rows and reports, deterministically:

- counts by mode and status, and live orders that still need reconciliation (`pending`,
  `unknown`);
- planned risk and average reward-to-risk per mode, from the approved proposals;
- realized P&L, R multiples, win rate, profit factor and expectancy **only** for live trades
  whose parent fill and one bracket-leg fill (same quantity) were reconciled from Alpaca;
  otherwise "unavailable". Replay trades never fill, so they never count;
- a warning until there are at least 20 closed trades (BRD: no performance claims from a
  small demo).

The gateway's `_order_details` keeps the parent's and the legs' fill prices for this.

## Failure handling

`failures.py` holds the timeouts (OpenAI 60 s per call with 2 retries, agent runs 120 s,
research 180 s per symbol, MCP start 45 s, Alpaca HTTP 15 s, Tavily 20 s with one retry for
temporary errors only) and `explain_failure()`, which maps exception types to plain language
and never shows a provider's own error text. A failing agent tool becomes an error result
(middleware), one failing symbol does not lose the others, and a failed scan is reported as
`scan_failed`, never as "no signal". See the README table and `tests/test_failure_handling.py`,
`tests/test_timeouts.py`, `scripts/check_failure_handling.py`.

## Retrieval and evaluation

`rag/knowledge.py` ranks the notes in `data/knowledge/` by keyword overlap and returns at most
three; `generate_answer()` answers from the given notes only, with filename citations.
`evals/` holds the evaluation suite: retrieval (15 cases), workflow routing, agent tool routing,
answer faithfulness and refusal, and research grounding. `evals/run_evals.py` writes the actual
results to `evals/results.md`.

## Replay vs. broker execution

Replay uses synthetic candles, a simulated account and simulated order results, and is labeled
in the UI and the journal (`mode = replay`). It cannot reach the broker. A live paper order is
possible only during regular market hours; an accepted order is not a fill, and the UI shows the
broker's actual status.

## Deployment

One AWS EC2 instance, public at http://54.198.199.173/ since 25 December 2026: nginx on port 80
proxies to Streamlit on the same machine, keys come from `.env` on the instance, and the journal
and checkpoints are SQLite files on its disk. There is no login and no HTTPS, so the public
instance is a demo, not a private deployment. See the README's Deployment section.

## Not built

- A vector store (Chroma) and embeddings; retrieval is keyword overlap over three notes.
- Firecrawl ingestion of external research pages.
- DeepEval; the LLM evaluations use a small structured-output judge in `evals/judge.py`.
- An LLM-written journal or performance commentary (the analyst is deterministic only).
- A natural-language intent classifier: the mode is chosen by the UI tab, and an unknown mode
  ends the graph without doing anything.
- A second strategy and a strategy registry beyond the single EMA 20/50 strategy.
- Authentication, HTTPS and managed storage for the deployed instance.
