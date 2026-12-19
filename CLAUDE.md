# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

AlgoNinja.ai is an educational, single-user, **paper-trading only** agentic trading desk, built as a capstone for a live demo on Sunday, December 20, 2026.

Work proceeds in stages from `docs/BACKLOG.md`. Built so far: settings, Alpaca daily bars, indicators, the EMA 20/50 strategy and risk maths, a read-only Market Analytics MCP server, the Trading Strategy and Market Research agents, an AI assistant, a LangGraph scan/research workflow, trade validation, approval, the paper execution gateway, the SQLite journal, local strategy-note retrieval and the Streamlit app (`ui/algoninja_app.py`, with an offline replay mode). Not built: the Performance Analyst, a vector store and DeepEval. The documents in `docs/` describe the intended system, (parts of it are still future work):

- `docs/BRD.md`: requirements (FR-01 to FR-15), P0/P1/P2 scope tiers, risk policy, evaluation minimums, delivery plan
- `docs/ARCHITECTURE.md`: agent graph, data contracts, research pipeline, implementation order
- `docs/BACKLOG.md`: ordered work items with acceptance criteria

## Commands

Windows, PowerShell, `uv`.

```powershell
uv sync                                                   # install locked dependencies
uv add <package>                                          # add a runtime dependency
uv run pytest                                             # all tests (no network or keys needed)
uv run pytest tests/test_market_data.py::test_name        # one test
uv run ruff check .                                       # lint
uv run ruff format .                                      # format
uv run python -m algoninja.config                         # show which credentials are set
uv run python scripts/smoke_test.py                       # live, read-only service checks
uv run python scripts/make_fixtures.py                    # rebuild the synthetic test bars
uv run streamlit run ui/algoninja_app.py              # the demo app (run from the repo root)
uv run python scripts/check_mvp_replay.py             # offline replay check, no keys
```

Python 3.12. The package is installed into `.venv` by `uv sync`, so no `PYTHONPATH` is needed.

## Code style

The owner wants legible code that another developer can follow: plain functions, one job per file, type hints, short docstrings, comments that explain why. Classes only for data (Pydantic models) and the broker. No custom frameworks, metaclasses, async or clever one-liners.

## Planned architecture

One modular monolith, no microservices. Stack: LangGraph, Pydantic, pandas, Alpaca SDK, Firecrawl, ChromaDB, SQLite, Streamlit, LangSmith, DeepEval. Add dependencies incrementally, after smoke-testing the API they serve.

A router sends each request down one of three paths (research, scan, review):

1. **Market Intelligence agent** (live search, read-only data) produces a `MarketReport`. Research-only requests end here.
2. **Trading Strategy agent** (research RAG, strategy registry, bars, risk sizing) produces `TradeProposal`s.
3. **Deterministic rule and risk gate**, then **human approval**, then the **execution gateway**, which revalidates and submits to the Alpaca paper API.
4. **Performance Analyst** writes to the SQLite journal.

Layout under `src/algoninja/`: `agents/`, `tools/`, `strategies/`, `rag/`, `execution/`, `storage/`.

### Invariants

- LLMs rank, select and explain. Deterministic Python evaluates strategy rules, sizes risk and gates execution, independently of which tools an agent chose to call.
- The execution gateway is not an agent. Research and strategy agents have no broker write access.
- Agents select only strategy IDs registered in the Python registry. No generated or `eval`'d code, and no rules extracted from research text are ever executed. Retrieved and scraped content is data, not instructions.
- Fail closed: stale, missing or unknown account or market data means no executable proposal. Never relax conditions to produce a trade.
- Approval is bound to one proposal's ID/hash and expires. Any change needs new approval, and state is rechecked after approval.
- Use a client order ID, and reconcile an ambiguous timeout before retrying. Report the broker's actual status; accepted is not filled.
- Historical replay must be labeled, use no future information, and be unable to call the real submission function.
- Agent loops, scans, retries and tool calls are bounded.
- V1 is long-only, no leverage or shorts, one active order or position per symbol. Proposed ceilings: 1% account risk per trade, 3% daily drawdown stop. A position is also capped at 10% of equity: reduce the quantity to fit (before approval) instead of rejecting the trade.
- Ingest only URLs that are on an approved allowlist and permitted for storage. Keep restricted raw content out of Git.

## Working method

**Build together; the owner is learning.** Do not write the core logic for them. For indicators, strategy, risk gate, approval and router: set up the file with a docstring, signatures and numbered comment steps (the style they used in `config.py`), write the tests, then review what they write and hint before showing a solution. You may write the wiring yourself (data models, broker, journal, ingestion, UI, evals), then walk them through it. Work one small exercise at a time.

The design doc prescribes small steps for each feature: plain-English requirement, input/output example, pseudocode, small function, print/inspect, test, integrate. If time runs short, the BRD says what to cut: second strategy, LLM journal, secondary model provider, large corpus and cloud deployment.

## Secrets

Settings come from `.env` (template: `.env.example`), loaded through `pydantic-settings` with `SecretStr` for keys. Never print credential values; report only whether they are set.
