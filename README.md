# AlgoNinja.ai: Research-Grounded Agentic Trading Desk

AlgoNinja.ai is an educational, **paper-trading only** trading desk built from cooperating AI agents and deterministic Python code. Agents research the market and propose trades. Fixed rules size the risk and gate every order, and a human approves each one before it reaches the Alpaca paper API. It is a capstone project and never touches real money.

**Live demo:** http://54.198.199.173/ (deployed on AWS EC2 on 25 December 2026). Use **Demo replay** mode; see [Deployment](#deployment) for what the public instance can do.


## What It Does

1. **Market research (read-only)**: a research agent searches recent news for a fixed watchlist and returns ranked candidates with source URLs, dates and stated uncertainty.
2. **Trade proposals (read-only)**: a strategy agent asks the Market Analytics MCP server to analyse a symbol (daily bars, EMA 20/50, ATR) and turns a BUY signal into a sized proposal with a stop and a target.
3. **Gated execution**: inside the LangGraph workflow, a deterministic risk gate checks every proposal, the run pauses for human approval of one exact proposal (a LangGraph interrupt, saved by a SQLite checkpointer), pauses again for the separate submit action, and only then the execution gateway submits to the Alpaca paper API (or, in replay, simulates) and reports the broker's real status.
4. **Performance review**: a deterministic Performance Analyst summarizes the SQLite journal. Realized P&L is shown only for reconciled, closed live trades.

## Architecture

AlgoNinja.ai finds systematic trading opportunities, researches the market context, and prepares risk-controlled trade proposals for human-approved paper execution.

![AlgoNinja.ai architecture](docs/architecture-diagram.png)

<details>
<summary>Diagram source (Mermaid)</summary>

```mermaid
flowchart TD
    U["Streamlit UI<br/>Scan · Research · Review"] --> W["LangGraph workflow<br/>SQLite checkpoints"]
    W -->|"Scan (live)"| T["Trading Strategy Agent<br/>MCP analyze_symbol · strategy notes"]
    W -->|"Scan (replay)"| RS["Synthetic candles<br/>no APIs"]
    T -->|"BUY candidates"| R["Market Research Agent<br/>Deep Agents · Tavily"]
    W -->|"Research only"| R
    R -->|"Research only"| O["Cited research report"]
    R -->|"Scan"| P["Trade proposal<br/>entry · stop · target · quantity"]
    RS --> P
    P --> G{"Deterministic risk gate<br/>1% risk · 10% cap · 3% drawdown"}
    G -->|"Passed"| H{{"Human approval<br/>interrupt, bound to proposal hash"}}
    G -->|"Refused"| N["No order"]
    H -->|"Rejected"| N
    H -->|"Approved, then Submit"| E["Execution<br/>paper gateway rechecks · or replay simulation"]
    E --> J["SQLite trade journal"]
    W -->|"Review"| A["Performance Analyst<br/>deterministic metrics"]
    J -.-> A

    classDef llm fill:#e8f1ff,stroke:#3575cd,color:#17365a
    classDef safe fill:#e9f7ee,stroke:#25864d,color:#164e31
    class T,R llm
    class G,H,E,A safe
```

</details>

There are three configured LLM roles: the trading strategy agent, the market research supervisor and its research specialist. Python calculates signals and risk; the LLMs do not submit orders. The risk gate, the human approval and the execution are nodes of the same LangGraph graph, so every entry point (the UI, the replay demo, the scripts) passes through them. Research-only requests never enter the execution path. Replay uses the same gate and approval but only simulates the order. The diagram above is current; the image shows the same design as presented at the demo. Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Deployment

The app runs on one AWS EC2 instance (Amazon Linux), deployed on 25 December 2026 and public at **http://54.198.199.173/**. nginx listens on port 80 and proxies to the Streamlit app on the same machine. The code is a clone of this repository; API keys are read from a `.env` file on the instance and are never in the repository.

```mermaid
flowchart LR
    B["Browser"] -->|"HTTP, port 80"| N["nginx<br/>reverse proxy"]
    subgraph EC2["AWS EC2 instance"]
        N -->|"localhost"| S["Streamlit app<br/>ui/algoninja_app.py"]
        S --> W["LangGraph workflow<br/>agents · risk gate · approval"]
        W --> D[("SQLite on instance disk<br/>trade journal · checkpoints")]
        K[".env<br/>paper keys"] -.-> S
    end
    W -->|"HTTPS"| A["Alpaca paper API<br/>and market data"]
    W -->|"HTTPS"| O["OpenAI"]
    W -->|"HTTPS"| T["Tavily"]
    W -.->|"optional"| L["LangSmith"]

    classDef aws fill:#fff4e5,stroke:#d9822b,color:#5c3a10
    class N,S,W,D,K aws
```

![Demo replay on the deployed AWS instance: a BUY on synthetic candles, approved and simulated](docs/replay_on_aws.png)

*Demo replay on the deployed instance (25 December 2026): the synthetic EMA crossover passed the risk gate, was approved, and the separate Simulate action recorded it in the journal with its approval ID. This is a simulation ("No broker request or fill"), not an Alpaca paper order.*

What this means for the public instance:

- **No login, so run it with `PUBLIC_DEMO=true`.** Anyone with the URL can use the app. With `PUBLIC_DEMO=true` in the instance's `.env` it offers Demo replay only: the mode switch is hidden, the Market intelligence and AI assistant tabs are off, and the backend refuses live work as well (the workflow runner refuses live scans, the gateway refuses to submit, and no agent starts). Without it, visitors would use the owner's OpenAI and Tavily quota and could submit **paper** orders on the owner's paper account during market hours. No real money is at risk either way.
- **HTTP only.** Traffic is not encrypted. No passwords or keys are entered in the app, but do not treat it as private.
- **Data stays on the instance.** The journal and workflow checkpoints are SQLite files under `data/runtime/` on the instance disk; they are lost if the instance is replaced.

Run it the same way on a server:

```bash
uv sync
cp .env.example .env    # then add your own paper keys; set PUBLIC_DEMO=true if the server is public
uv run streamlit run ui/algoninja_app.py --server.address 127.0.0.1 --server.port 8501
```

with nginx (or another reverse proxy) forwarding port 80 to `127.0.0.1:8501`. Streamlit uses WebSockets, so the proxy must pass the `Upgrade` and `Connection` headers.

## Key Design Decisions

| Decision | Approach | Why |
|---|---|---|
| Who decides what | LLMs rank, select and explain. Deterministic Python evaluates rules, sizes risk and gates execution. | A model can be wrong or manipulated. The numbers behind an order must not depend on it. |
| Strategy | Long-only EMA 20/50 crossover on **completed daily bars**. Stop is entry − 2×ATR(14), target is entry + 2×risk. | One simple, explainable strategy is easier to test than several. |
| Position size | `floor(equity × 1% ÷ risk per share)`, capped at 10% of equity by **reducing the quantity**. | With 2×ATR stops, rejecting oversized trades would reject almost everything. |
| Data quality | Bars are validated (minimum 150, no NaN, sane high/low, ordered, not stale). Anything bad means no proposal. | Fail closed: never relax a rule to produce a trade. |
| MCP | A thin, read-only FastMCP server over stdio. Tools take a **symbol**, not raw prices. | The server fetches and validates its own data, so an agent cannot feed it made-up prices. |
| Web research | Search results are treated as untrusted data, searches per run are capped, and every claim needs a URL and date. | Prevents prompt injection from news pages and fabricated evidence. |
| Approval | A LangGraph interrupt inside the workflow. Bound to one proposal's hash, recorded in the journal, expires after 5 minutes, and state is rechecked afterwards. | Any change to a proposal needs fresh approval, and no code path can submit without a recorded approval. |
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
| Web news search (Tavily, last 7 days, timeout, one retry, secret-safe errors) | Done | `tools/web_search.py` |
| LangGraph workflow: scan, research, review; risk gate, approval and execution as graph nodes | Done | `workflows/trading_workflow.py`, `workflows/gated_nodes.py` |
| Human approval as LangGraph interrupts with a SQLite checkpointer | Done | `workflows/runner.py` |
| Trade validation: 1% risk, 10% position cap (quantity reduced), 3% drawdown stop | Done | `execution/trade_validator.py` |
| Approval bound to the exact proposal, recorded, expires in 5 minutes | Done | `execution/approval.py` |
| Paper execution gateway: revalidation, client order ID, timeout reconciliation | Done (mocked tests; live submit needs market hours) | `execution/gateway.py`, `execution/paper_broker.py` |
| SQLite trade journal with atomic claims and recorded approvals | Done | `storage/trade_journal.py` |
| Performance Analyst (deterministic; review mode and Trade journal tab) | Done (no closed live trades yet, so realized P&L shows as unavailable) | `agents/performance_analyst.py` |
| Failure handling: timeouts, retries, plain-language errors | Done, live-verified | `failures.py`, `scripts/check_failure_handling.py` |
| Strategy notes and keyword retrieval with filename citations | Done | `rag/knowledge.py`, `data/knowledge/` |
| Streamlit UI with labeled offline replay mode | Done | `ui/algoninja_app.py`, `workflows/demo_mvp.py` |
| Evaluation suite with saved results | Done | `evals/`, [results](evals/results.md) |
| Chroma vector store, Firecrawl ingestion, DeepEval | Not built | |
| LLM-written performance commentary, second strategy | Not built | |

The full requirement list is in [the BRD](docs/BRD.md), with ordered work items in [the backlog](docs/BACKLOG.md).

## Project Structure

```
algoninja-ai/
├── pyproject.toml            # dependencies, Python 3.12, ruff and pytest settings
├── .env.example              # template for your own paper credentials
├── docs/
│   ├── BRD.md                # business requirements and scope tiers
│   ├── ARCHITECTURE.md       # technical design as built
│   ├── BACKLOG.md            # ordered work items with acceptance criteria
│   ├── MVP_DEMO.md           # demo script
│   └── presentation/         # capstone deck
├── src/algoninja/
│   ├── config.py             # settings, watchlist, credential check
│   ├── failures.py           # timeouts, plain-language errors, credential checks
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
│   │   ├── trading_strategy.py  # MCP client agent (read-only tools)
│   │   ├── market_research.py   # news research supervisor + researcher subagent
│   │   ├── assistant.py         # AI assistant tab: runs the strategy agent
│   │   └── performance_analyst.py  # deterministic journal metrics (no LLM)
│   ├── workflows/
│   │   ├── state.py          # TradingState
│   │   ├── nodes.py          # strategy, research and proposal nodes
│   │   ├── gated_nodes.py    # risk gate, human approval, execution, performance nodes
│   │   ├── trading_workflow.py  # the graph and its routing
│   │   ├── runner.py         # start/resume checkpointed runs (SQLite)
│   │   └── demo_mvp.py       # replay: synthetic strategy step and simulated execution
│   ├── execution/            # validator, approval, paper broker, gateway (only place orders are sent)
│   ├── storage/              # SQLite trade journal and approvals
│   └── rag/                  # strategy-note retrieval and answers
├── evals/                    # evaluation suite; run_evals.py writes results.md
├── scripts/                  # live read-only checks, offline replay check, fixture builder
├── tests/                    # pytest, no network or keys needed
├── data/
│   ├── fixtures/             # synthetic bars ending on an EMA cross
│   ├── knowledge/            # strategy notes used for retrieval
│   └── runtime/              # journal and checkpoints, created at runtime (git-ignored)
└── ui/                       # Streamlit app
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
| `PUBLIC_DEMO` | `true` on a public server: Demo replay only (see [Deployment](#deployment)) | No (default `false`) |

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
uv run python scripts/check_failure_handling.py # make each service fail on purpose (live, read-only)
uv run python scripts/check_mvp_replay.py      # offline replay through the workflow's interrupts
uv run python scripts/make_fixtures.py         # rebuild the synthetic test bars
uv run python evals/run_evals.py               # all evaluations; writes evals/results.md
uv run python evals/run_evals.py --offline     # deterministic evaluations only
uv run streamlit run ui/algoninja_app.py       # the app
```

Every script above is read-only. None of them places an order.

## When Something Fails

Failures must never crash the app and never look like success. Every external call has a time limit, and the app tells the person what happened in plain words. Provider error text can echo parts of an API key, so only the error type is ever shown or logged.

| Failure | What the user sees | What the system does |
|---|---|---|
| A key is missing | "Not configured: OpenAI" (also in the sidebar Service status) | Refuses to start the agent; Demo replay still works with no keys |
| A key is rejected or a quota is used up | "A service rejected the API key" / "is limiting requests" | Stops with a clear message, no retry on permanent errors |
| The model or an agent does not answer | "The assistant did not finish within 120 seconds and was stopped" | Model calls time out at 60 s and retry twice; whole agent runs are bounded |
| News search fails | The report says the search was unavailable | Retries once, then returns the error to the agent as a result so it answers without news |
| A tool fails inside an agent | The agent explains that the tool is unavailable | Middleware turns the exception into an error result; the run continues |
| One symbol fails in a scan or research | A partial result with a warning naming the symbol | Each symbol is isolated; the others are kept |
| The whole scan fails | "The scan could not run, so this is NOT a 'no signal' result" | Status `scan_failed`; no proposals; never shown as "no setup" |
| The language model is down (strategy notes) | The matching notes, labeled "without a written answer" | Falls back to local retrieval |
| Alpaca does not respond | "A service took too long to respond" | 15 s request timeout on every Alpaca client |
| An order submission is ambiguous | Status `unknown`, with "check Alpaca; do not retry" | Reconciled, never retried |
| The journal cannot be written | The order result plus a journal warning | The broker result is still shown; the app does not crash |

Tests for all of these are in `tests/test_failure_handling.py` and `tests/test_timeouts.py` (which builds the real Alpaca clients with fake keys and checks the timeout each request would carry). `scripts/check_failure_handling.py` makes the real services fail on purpose (tiny timeouts, invalid keys) and was run against Alpaca, Tavily and OpenAI: each failed fast with the plain-language message, Tavily retried a timeout once and did not retry an invalid key.

## Testing

`uv run pytest` runs offline with fixtures and fakes, so it needs no keys or network. `tests/conftest.py` gives every test its own journal and checkpoint files, so no test touches `data/runtime/`. The tests cover indicators, the EMA strategy and sizing, risk maths, bar validation, the MCP tool, news search, the agents' read-only tool sets, the workflow's risk gate and approval interrupts (approve, reject, wrong proposal, expired approval, a submit that tries to skip approval, a finished run resumed again), the Streamlit flows, the Performance Analyst, failure handling and timeouts. One test parses every module in `ui/`, `scripts/`, `evals/` and `src/` and fails if anything other than the workflow's gated nodes imports `approve`, `submit_paper_trade` or `simulate_trade`.

## Evaluation

`uv run python evals/run_evals.py` runs the suite and writes the real output to [evals/results.md](evals/results.md). Scores from the latest run (25 December 2026, gpt-4o for answers and as judge). The run's header says "uncommitted changes" because it ran just before commit `478edb6`; the application code it measured is unchanged in that commit and in the deployed version. All 27 metrics in `results.md` match the raw `evals/results.json`, and the deterministic sections reproduce exactly when rerun:

| Evaluation | Cases | Result |
|---|---|---|
| Retrieval, in scope | 12 | MRR 0.958 · top-1 0.917 · hit rate@3 1.0 · precision@3 0.333 |
| Retrieval rejection, out of scope | 3 | 0.667 (the options-straddles question still retrieves a note) |
| Answer-level refusal, out of scope (given all notes) | 3 | 1.0 |
| Answer faithfulness, in scope (LLM judge) | 12 | mean 0.979 · citation validity 1.0 · false refusals 0 |
| Workflow routing (real graph, fake agents) | 9 | path accuracy 1.0 · executions without approval 0 |
| Agent tool routing (live assistant) | 8 | 0.875 (answered the broker-fill question without checking the notes) |
| Research grounding (live, 3 symbols) | 3 | citation precision 1.0, but only 1 of 3 reports cited any URL |

These are small samples, the judge is the same model as the generator, and the corpus has three notes. They show the system behaves as designed on labeled cases; they say nothing about trading performance.

## Safety

- **Paper trading only.** There is no live-money path.
- **Fail closed.** Stale, missing or unknown data means no executable proposal.
- **Least privilege.** Research and strategy agents have no broker write access.
- **Human in the loop.** Execution is a node of the workflow that is reachable only after a recorded human approval of the exact proposal, and only after a second, separate submit action.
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
