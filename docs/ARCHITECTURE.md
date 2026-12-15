# AlgoNinja.ai — Technical Design v1.0
Proposed implementation, not a completed system.

## Runtime
One Python 3.12 application, uv, LangGraph, Pydantic, pandas, Alpaca SDK, Firecrawl, ChromaDB, SQLite, Streamlit, pytest, LangSmith and DeepEval. Start with one available OpenAI model and configure research model independently. Select versions only after API and environment smoke tests. Search provider TBD. No microservices.

## Responsibilities
| Role | Intelligence and tools | Output |
|---|---|---|
| Supervisor/router | Routes research, scan, review; deterministic route first, LLM classification only if useful | Intent and graph transition |
| Market Intelligence Agent | Live search and read-only data; ranks a bounded watchlist | MarketReport with sourced candidates |
| Trading Strategy Agent | Research retrieval, approved registry, bars, indicators, strategy evaluator and risk sizing | TradeProposal(s) with evidence |
| Performance Analyst | SQL history and deterministic metrics, optional LLM journal | JournalEntry/report |
| Execution gateway (not an agent) | Mandatory revalidation, approval binding, broker submission and reconciliation | ExecutionResult |

## Graph
```mermaid
flowchart TD
    UI[Streamlit / CLI] --> R[Supervisor / router]
    R -->|Research| M[Market Intelligence Agent]
    R -->|Scan| M
    R -->|Review| J[Performance Analyst]
    M -->|Research only| END[Return report]
    M -->|Scan candidates| T[Trading Strategy Agent]
    K[Research RAG] --> T
    S[Approved Python strategy registry] --> T
    D[Alpaca bars] --> T
    T --> G[Deterministic rule and risk gate]
    G -->|Invalid, next candidate| T
    G -->|Scan exhausted| J
    G -->|Qualified| H[Human approval]
    H -->|Approved| E[Revalidate and paper gateway]
    H -->|Declined| J
    E --> B[Alpaca paper API]
    B --> J
    J --> DB[(SQLite journal)]
```
Bound scan count and tool iterations; research-only route never submits orders. Mandatory gate runs independently of agent tool choices. Research agent has no broker write permissions. Approval is for a specific proposal, not blanket permission.

## Data contracts
- `MarketReport`: run_id, as_of, candidate list, sources, uncertainties.
- `ResearchHit`: document_id, excerpt, URL, research_type, timeframe, score, provenance.
- `StrategySpec`: strategy_id, version, supported assets/timeframe, parameter schema; authoritative registry in Python.
- `RuleResult`: rule_id, mandatory, passed, observed_value, expected_value, bar timestamp.
- `TradeProposal`: proposal_id, strategy_id/version, symbol, side, entry/stop/target, quantity, timestamp, evidence references.
- `RiskAssessment`: approved, reason codes, account snapshot timestamp, computed risk, policy version.
- `Approval`: proposal hash, decision, timestamp, expiry.
- `ExecutionResult`: client_order_id, broker_order_id, status, actual fill data if present, error.
- `JournalEntry`: run_id, proposal_id, factual evidence, execution status, optional commentary.

Graph state carries IDs, validated objects, errors, remaining candidates, mode and status. Keep raw bar data and documents in tools/storage where possible, not model prompts. Start sequentially; no concurrent state reducers needed until parallelism is introduced. SQLite journal persists business events; LangGraph checkpoints are separate and optional for V1. Use a stable session ID for approval flow if persistent interrupts are implemented.

## Research pipeline
Offline approved URL manifest → Firecrawl Markdown → clean/deduplicate → attach metadata → chunk by section → embeddings → one Chroma collection with source/family/timeframe filters. Use a small permitted corpus. Source text is data, never instructions. Never execute extracted rules. Store raw material locally only where permitted; exclude from repo. Live search is a separate read-only runtime tool. Research relevance does not establish profitability or suitability.

## Replay vs. broker execution
Historical replay uses fixed bars and historical/as-of-compatible evidence, simulated order results and explicit replay labels; it cannot call the real paper submission function. Record a separate genuine paper API submission and status lookup during an available market session before Sunday. An accepted order is not necessarily filled. UI must display the actual broker status. Avoid mixing replay quotes with real order submission.

## Implementation order
1. Setup and credential smoke tests; inspect data shapes.
2. Deterministic strategy/risk functions with positive and negative fixtures.
3. Paper gateway, approval and idempotency; test mock then genuine paper account.
4. Market intelligence and Trading Strategy agents with structured contracts.
5. Firecrawl corpus and retrieval tool; integrate into graph.
6. UI, SQLite journal, trace and evaluation runner.
7. Record demo, rehearse and package.

Each step: plain-English requirement → input/output example → pseudocode → small function → print/inspect → test → integrate.
