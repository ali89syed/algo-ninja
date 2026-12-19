# AlgoNinja.ai: Research-Grounded Agentic Trading Desk

AlgoNinja.ai is an educational, **paper-trading only** trading desk built from cooperating AI agents and deterministic Python code. Agents research the market and propose trades. Fixed rules size the risk and gate every order, and a human approves each one before it reaches the Alpaca paper API. It is a capstone project and never touches real money.

> **Status:** MVP complete for the Sunday, December 20, 2026 demo. See [What works today](#what-works-today) for what is built and what is not.

## What It Does

1. **Market research (read-only)**: a research agent searches recent news for a fixed watchlist and returns ranked candidates with source URLs, dates and stated uncertainty.
2. **Trade proposals (read-only)**: a strategy agent asks the Market Analytics MCP server to analyse a symbol (daily bars, EMA 20/50, ATR) and turns a BUY signal into a sized proposal with a stop and a target.
3. **Gated execution (planned)**: a deterministic risk gate, then human approval bound to one proposal, then an execution gateway that submits to the Alpaca paper API and reports the broker's real status.

## Architecture

AlgoNinja.ai finds systematic trading opportunities, researches the market context, and prepares risk-controlled trade proposals for human-approved paper execution.

![AlgoNinja.ai architecture](docs/architecture-diagram.png)

<details>
<summary>Diagram source (Mermaid)</summary>

```mermaid
flowchart TD
    U["User request<br/>Research · Scan · Review"] --> W["Workflow coordinator<br/>LangGraph"]
    W -->|"Scan"| T["Trading Strategy Agent<br/>Alpaca data · MCP · EMA strategy"]
    T -->|"Qualified candidate"| R["Market Research Agent<br/>Deep Agents · Research specialist · Tavily"]
    K["Strategy knowledge (RAG)<br/>Curated research"] -.-> T
    T -->|"No new setup"| N["Continue scanning or report"]
    R -->|"Scan only"| P["Build trade proposal<br/>Entry · stop · target · quantity"]
    P --> H{"Risk checks + human approval"}
    H -->|"Approved and revalidated"| E["Alpaca paper trading<br/>Submit and reconcile order"]
    H -->|"Not approved"| N
    E --> J["Trade journal & performance review"]
    W -->|"Research only"| R
    R -->|"Research only"| O["Cited research report"]
    W -->|"Review"| J

    classDef llm fill:#e8f1ff,stroke:#3575cd,color:#17365a
    classDef safe fill:#e9f7ee,stroke:#25864d,color:#164e31
    class T,R llm
    class H,E safe
```

</details>

There are three configured LLM roles: the trading strategy agent, the market research supervisor and its research specialist. Python calculates signals and risk; the LLMs do not submit orders. The overview shows the target MVP, including planned orchestration, RAG, approval, execution and journaling. Research-only requests never enter the execution path. Historical replay uses simulated orders only.

## Key Design Decisions

| Decision | Approach | Why |
|---|---|---|
| Who decides what | LLMs rank, select and explain. Deterministic Python evaluates rules, sizes risk and gates execution. | A model can be wrong or manipulated. The numbers behind an order must not depend on it. |
| Strategy | Long-only EMA 20/50 crossover on **completed daily bars**. Stop is entry − 2×ATR(14), target is entry + 2×risk. | One simple, explainable strategy is easier to test than several. |
| Position size | `floor(equity × 1% ÷ risk per share)`, capped at 10% of equity by **reducing the quantity**. | With 2×ATR stops, rejecting oversized trades would reject almost everything. |
| Data quality | Bars are validated (minimum 150, no NaN, sane high/low, ordered, not stale). Anything bad means no proposal. | Fail closed: never relax a rule to produce a trade. |
| MCP | A thin, read-only FastMCP server over stdio. Tools take a **symbol**, not raw prices. | The server fetches and validates its own data, so an agent cannot feed it made-up prices. |
| Web research | Search results are treated as untrusted data, searches per run are capped, and every claim needs a URL and date. | Prevents prompt injection from news pages and fabricated evidence. |
| Approval | Bound to one proposal's hash, expires, and state is rechecked afterwards. | Any change to a proposal needs fresh approval. |
| Orders | Client order ID, ambiguous timeouts reconciled before retrying, and the broker's real status reported. | "Accepted" is not "filled". |
| Replay | Labeled, uses no future data, and cannot call the real submission function. | A replay must never be mistaken for a live result. |

Risk ceilings: **1%** account risk per trade, **10%** of equity per position, **3%** daily drawdown stop. V1 is long-only with no leverage or shorts, and one order or position per symbol.

## What Works Today

| Area | Status | Where |
|---|---|---|
| Settings and credential check (`SecretStr`, never printed) | Done | `config.py` |
| Alpaca daily bars with validation | Done | `tools/market_data.py` |
| EMA, ATR and signal helpers | Done | `tools/indicators.py`, `tools/signals.py` |
| Risk maths: stop, target, position size, reward ratio | Done | `tools/risk_management.py` |
| EMA 20/50 strategy and trade proposal | Done | `strategies/ema_momentum.py` |
| Market Analytics MCP server (`analyze_symbol`) | Done | `mcp_servers/market_analytics.py` |
| Trading Strategy agent (MCP client + local strategy notes) | Done, live-tested | `agents/trading_strategy.py` |
| Market Research agent (Deep Agents + Tavily) | Done, live-tested | `agents/market_research.py` |
| AI assistant tab (tool calls, retrieved notes and answer shown) | Done, live-tested | `agents/assistant.py`, `ui/algoninja_app.py` |
| Web news search (Tavily, last 7 days, secret-safe errors) | Done | `tools/web_search.py` |
| Trade validation: 1% risk, 10% position cap (quantity reduced), 3% drawdown stop | Done | `execution/trade_validator.py` |
| Approval bound to the exact proposal, expires in 5 minutes | Done | `execution/approval.py` |
| Paper execution gateway: revalidation, client order ID, timeout reconciliation | Done (mocked tests; live submit needs market hours) | `execution/gateway.py`, `execution/paper_broker.py` |
| SQLite trade journal with atomic claims | Done | `storage/trade_journal.py` |
| Strategy notes and keyword retrieval with filename citations | Done | `rag/knowledge.py`, `data/knowledge/` |
| LangGraph workflow (scan, research) | Done | `workflows/` |
| Streamlit UI with labeled offline replay mode | Done | `ui/algoninja_app.py`, `workflows/demo_mvp.py` |
| Retrieval evaluation (MRR) | Done (3 cases) | `evals/mvp_retrieval.py` |
| Performance Analyst agent, review mode | Not built | |
| Chroma vector store and precision@k, DeepEval | Not built | |

The full requirement list is in [the BRD](docs/BRD.md), with ordered work items in [the backlog](docs/BACKLOG.md).

## Project Structure

```
algoninja-ai/
├── pyproject.toml            # dependencies, Python 3.12, ruff and pytest settings
├── .env.example              # template for your own paper credentials
├── docs/
│   ├── BRD.md                # business requirements and scope tiers
│   ├── ARCHITECTURE.md       # agent graph, data contracts, build order
│   └── BACKLOG.md            # ordered work items with acceptance criteria
├── src/algoninja/
│   ├── config.py             # settings, watchlist, credential check
│   ├── tools/
│   │   ├── market_data.py    # completed daily bars from Alpaca + validation
│   │   ├── indicators.py     # EMA, ATR, SMA, RSI, relative volume
│   │   ├── signals.py        # crossover, crossunder, trend
│   │   ├── risk_management.py# stop, target, position size, reward ratio
│   │   └── web_search.py     # Tavily news search (untrusted results)
│   ├── strategies/
│   │   └── ema_momentum.py   # evaluate_strategy, build_trade_proposal
│   ├── mcp_servers/
│   │   └── market_analytics.py  # read-only MCP server (analyze_symbol)
│   ├── agents/
│   │   ├── market_research.py   # news research supervisor + researcher subagent
│   │   └── trading_strategy.py  # MCP client agent that proposes trades
│   ├── workflows/            # LangGraph state, nodes, graph, offline replay demo
│   ├── execution/            # validator, approval, paper broker, gateway (only place orders are sent)
│   ├── storage/              # SQLite trade journal
│   └── rag/                  # strategy-note retrieval
├── scripts/                  # live, read-only check scripts and fixture builder
├── tests/                    # pytest, no network or keys needed
├── data/
│   ├── fixtures/             # synthetic bars ending on an EMA cross
│   └── knowledge/            # research notes (planned)
├── evals/                    # evaluation cases (planned)
└── ui/                       # Streamlit app (planned)
```

## Getting Started

### Prerequisites

- Windows with PowerShell (the commands below are PowerShell)
- [uv](https://docs.astral.sh/uv/) and Python 3.12
- An Alpaca **paper** trading account and API keys
- An OpenAI API key, and a Tavily API key for news search
- Optional: a LangSmith key for tracing

### Installation

```powershell
git clone https://github.com/ali89syed/algo-ninja.git
cd algo-ninja
uv sync
Copy-Item .env.example .env
```

Fill in `.env` with your own **paper** credentials. Do not paste secrets into chat or commit them. `.env` is git-ignored.

### Environment Variables

| Variable | Purpose | Required |
|---|---|---|
| `ALPACA_API_KEY`, `ALPACA_SECRET_KEY` | Paper trading account and market data | Yes |
| `ALPACA_PAPER` | Keep `true`. This project is paper only. | Yes |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | Agent LLM | Yes, for agents |
| `RESEARCH_MODEL` | Optional separate model for the research agent | No |
| `TAVILY_API_KEY` | News search | Yes, for research |
| `FIRECRAWL_API_KEY` | Ingest research pages (only URLs you have approved) | No, planned |
| `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` | Tracing | No |

Check which are set (values are never shown):

```powershell
uv run python -m algoninja.config
```

### Run

```powershell
uv run pytest                                  # all tests, no keys needed
uv run ruff check .                            # lint
uv run python scripts/smoke_test.py            # live key check, places no orders
uv run python scripts/check_market_data.py     # strategy result for one symbol
uv run python scripts/check_mcp.py             # start the MCP server and call analyze_symbol
uv run python scripts/check_web_search.py      # live Tavily news search
uv run python scripts/check_trading_agent.py   # strategy agent via MCP (uses OpenAI)
uv run python scripts/check_market_research.py # research agent (uses OpenAI and Tavily)
uv run python scripts/check_assistant.py       # assistant picks MCP + knowledge tools (uses OpenAI)
uv run python scripts/make_fixtures.py         # rebuild the synthetic test bars
```

Every script above is read-only. None of them places an order.

## Testing

Tests run offline using a saved fixture of synthetic bars and a fake Tavily client, so they need no keys. They cover indicators, the EMA strategy and proposal sizing, the risk maths, bar validation (stale, missing, bad prices), the MCP tool and the news search wrapper. Planned evaluations will add routing accuracy, retrieval quality (MRR and precision@k) and answer faithfulness.

## Safety

- **Paper trading only.** There is no live-money path.
- **Fail closed.** Stale, missing or unknown data means no executable proposal.
- **Least privilege.** Research and strategy agents have no broker write access.
- **Bounded loops.** Searches, tool calls and scans have fixed limits.
- **Untrusted content.** Retrieved and scraped text is data, never instructions. Only strategy IDs registered in Python can be selected, and no generated code is ever run.
- **Secrets.** Keys live in `.env`, are wrapped in `SecretStr`, and are never printed.

## Extending the System

- **Add a strategy:** write one function in `strategies/` that returns the same result dictionary, register its ID, and add fixture-based tests. Agents may only choose registered IDs.
- **Change the watchlist:** edit `WATCHLIST` in `config.py`.
- **Add an MCP tool:** add one read-only function to `mcp_servers/market_analytics.py` that takes a symbol and fetches its own data.

## Documentation

- [Business requirements](docs/BRD.md)
- [Technical design](docs/ARCHITECTURE.md)
- [Implementation backlog](docs/BACKLOG.md)
- [Capstone presentation (PowerPoint)](docs/presentation/AlgoNinja_Capstone_Demo.pptx)
- [Demo script](docs/MVP_DEMO.md) and [implementation notes](CLAUDE_IMPLEMENTATION.md)

## Disclaimer

Educational project. Nothing here is financial advice, and it is not intended for real-money trading.
