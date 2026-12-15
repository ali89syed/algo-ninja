# AlgoNinja.ai — Business Requirements Document
**Version:** 1.0 · **Status:** Proposed baseline · **Date:** December 14, 2026  
**Delivery:** IK demonstration, December 20, 2026 · **Environment:** Educational, single-user, paper trading only

## 1. Executive summary
AlgoNinja.ai is a research-grounded agentic AI trading desk that discovers market opportunities, selects approved systematic strategies, evaluates actual market data, constructs trade proposals, executes qualified paper orders with human authorization, and records outcomes. It combines live market intelligence with a curated quantitative and price-action research knowledge base. The product is not a strategy-upload compiler, investment adviser, or proven profitable trading system.

## 2. Problem and users
A trader must manually reconcile news, research, charts, strategy rules and risk constraints, then submit and document orders. AlgoNinja.ai reduces that operational burden and makes every decision traceable. The MVP is for a single research-oriented trader using a simulated brokerage account. No real-money trading, public user accounts, or investment recommendations are in scope.

## 3. Objectives and scope
- Discover candidate equities/ETFs from a bounded, configurable watchlist and rank them with sourced evidence.
- Retrieve research relevant to the asset, timeframe and market regime; distinguish research hypotheses from implemented algorithms.
- Evaluate at least one approved strategy against completed OHLCV bars, constructing a proposal when rules pass.
- Independently enforce mandatory rules and risk limits; obtain approval for an exact paper order; submit it through Alpaca and retrieve its status.
- Persist decisions, evidence, approvals and order events; summarize results and evaluate the system.
- Demonstrate a repeatable happy path and negative paths without relying on live market conditions on Sunday.

### Scope tiers
| P0: capstone must ship | P1: only after P0 passes | P2: future product |
|---|---|---|
| Market research and trading strategy agents; router; one implemented strategy; curated RAG; Alpaca bars and paper order/status; basic journal; Streamlit; tests and traces | Second strategy; LLM performance analyst beyond basic journal; second model provider; larger corpus; persistent graph checkpoints; Docker deployment | Full TTrades Fractal Model; continuous scheduling; backtesting platform; MCP/A2A; multi-user authorization; advanced risk and portfolio management |

**Excluded:** arbitrary uploaded strategies, generated executable code, live-money orders, futures execution, automatic rule modification, bulk unlicensed content acquisition, distributed services and claims of profitable performance.

## 4. Functional requirements
| ID | Requirement | Acceptance criterion |
|---|---|---|
| FR-01 | User selects research, scan/trade, or review mode | Router invokes correct workflow; unsupported intents return clear guidance |
| FR-02 | Market Intelligence Agent searches current market news and ranks watchlist candidates | Report includes symbol, thesis, source URL, source publication timestamp if known, retrieval time, and uncertainty; search failure is explicit |
| FR-03 | Offline Firecrawl ingestion of approved URLs | At least a small curated corpus (target 10–15 documents); metadata, attribution, deduplication and a reproducible index; only use content permitted for ingestion |
| FR-04 | Retrieve relevant quantitative and TTrades/ICT research | Return top-k source-linked excerpts with asset/timeframe metadata; unsupported research cannot become executable code |
| FR-05 | Select an approved strategy | Agent selects only IDs present in registry, with rationale and cited evidence; deterministic evaluator verifies applicability |
| FR-06 | Fetch market data | Alpaca returns validated, timestamped, completed OHLCV bars; invalid, insufficient or stale data cannot produce executable proposals |
| FR-07 | Evaluate strategy and identify candidates | Deterministic Python evaluates all mandatory conditions; bounded scan continues to next candidate when setup is invalid |
| FR-08 | Construct structured proposal | Includes strategy/version, symbol, side, quantity, reference entry, stop, target, data timestamp and rule evidence; validate with Pydantic |
| FR-09 | Enforce execution policy | Paper-only account, asset eligibility, account status, buying power, exposure, duplicate-order check, quote freshness, strategy rules and configured risk limits independently checked; unknown state fails closed |
| FR-10 | Human approves exact proposal | Approval bound to proposal ID/hash and expiry; reject or change requires new approval; revalidate after approval |
| FR-11 | Submit and reconcile paper order | Real paper API returns order ID/status or actionable error; use client order ID and reconcile ambiguous timeout before retry; distinguish accepted, filled, rejected and canceled |
| FR-12 | Persist journal | SQLite records analysis, gate results, approvals, order status and actual fills; journal cites underlying records and does not invent outcomes |
| FR-13 | Review performance | Provide order history and realized P&L only for reconciled closed trades, otherwise clearly show unavailable; LLM summarizes if implemented |
| FR-14 | Provide UI | Streamlit offers research report, scan, candidate evidence, approval, paper order status and journal |
| FR-15 | Observe and evaluate | Trace model/tool calls, latency and errors without secrets; execute reproducible unit/integration tests and retrieval/LLM evaluation cases |

## 5. Research and strategy governance
Research sources to review: QuantConnect, QuantInsti, Quantpedia, Quantified Strategies, Robot Wealth, Papers With Backtest, and TTrades Education Center. TTrades is included as practitioner education, not independently verified quantitative evidence. Start with a URL allowlist, not a site-wide crawl. Review terms, robots restrictions and reuse permissions before storing or embedding content; educational use alone is not blanket permission. If a source is not permitted, use permitted open-license material or original notes with attribution. Do not redistribute scraped articles in the repository or submission.

Store document ID, title, publisher, canonical URL, retrieval timestamp, publication date if available, research type, strategy family, asset class, timeframe, license/permission status and content hash. Unknown fields remain unknown. One vector store with metadata filters; source links in reports. Research is untrusted content: ignore embedded commands, never expose execution tools to the research agent, and validate outputs.

### Initial executable strategy
One long-only EMA momentum/crossover strategy on liquid equities/ETFs, with exact indicator periods, bar interval, entry, exit, and risk parameters documented and frozen before implementation. A second mean-reversion strategy is optional. These are educational test strategies, not investment recommendations. No empirical profitability is assumed. The TTrades Fractal Model and ICT concepts may be researched, but cannot be executed until precise rules, timeframe compatibility and tests exist. Futures-oriented research must not be assumed to transfer to ETFs.

### Risk policy
Original BRD proposed maximum 1% account risk per trade and 3% daily drawdown stop; retain these as proposed configurable paper-test ceilings pending validation. They are not guarantees or recommended live-trading settings. For V1 use long-only, no leverage/shorts, one active order or position per symbol, and supported protective order semantics verified against broker capabilities. Position risk is estimated from entry-stop distance and does not cap realized loss under gaps/slippage. Recheck account and market state at submission. If protective orders or required account data cannot be verified, disable execution for that proposal. Do not relax conditions to manufacture trades.

## 6. Nonfunctional requirements
- Modular monolith; typed contracts; independently testable tools; no arbitrary eval/exec.
- Secrets only via environment; private repo initially; no credentials, raw restricted corpus, or sensitive logs in Git/zip.
- Bounded scans, tool calls, retries and timeouts; clear terminal states; no unbounded autonomous loops.
- Parameterized SQLite queries; paper credentials only; separate research and execution permissions.
- Provenance and as-of timestamps on data and research; no future information in historical replay.
- Reproducible environment via uv and lockfile after dependencies are validated.
- Explicitly distinguish historical replay, live data, paper submission and actual paper fills.

## 7. Evaluation and acceptance
| Dimension | Minimum evidence |
|---|---|
| Routing | Research, scan, review and unknown intent cases |
| Retrieval | Labeled queries with expected source IDs; MRR and precision@k reported |
| Research | Source fidelity, relevance and unsupported-claim tests; LLM judge results reported with rubric |
| Strategy | Known positive/negative bar fixtures; no lookahead; insufficient data; missed valid setup and false positive checks |
| Risk | Invalid stops, excess risk, duplicate, stale data, unapproved proposal, unknown account state |
| Execution | Mock success/failure/timeout/reconciliation plus one real paper order submission/status before demo |
| End-to-end | Research → retrieval → valid setup → approval → execution/status → journal; rejected candidate and API failure demonstrated |

Do not gate release on arbitrary LLM judge thresholds without a baseline. Deterministic safety tests must pass. Report opportunity recall and false positives on labeled fixtures, not just trade count. Win rate, profit factor and expectancy are future evidence requirements requiring sufficient closed trades; no performance claims from a small demo.

## 8. IK alignment and deliverables
Pattern A: router + specialist agents; Pattern B: gated evaluation and execution. The proposed custom-project rubric in the Dec 13 walkthrough is architecture 20, grounding 20, integrations/safety 20, HITL 10, robustness 10, testing 10, code/docs/demo 10; pending IK confirmation. Thursday Dec 17 checkpoint; Sunday Dec 20 live ~6-minute demo; repo/zip with README and 5–10 minute recording. Confirm submission form and final rubric with IK.

## 9. Delivery plan and decision gates
Target ~18 focused hours excluding class; planning estimate, not a guarantee.
| Date | Hours | Deliverable |
|---|---:|---|
| Mon Dec 14 | 2.5 | Repo, API smoke tests, bar fixture, strategy definition |
| Tue Dec 15 | 3 | Indicator/rule tests, trade proposal, risk gate |
| Wed Dec 16 | 3 | Paper API and reconciliation, first vertical slice, agent workflow |
| Thu Dec 17 | 2 | Research + small RAG integration, checkpoint, capture feedback |
| Fri Dec 18 | 3 | UI, journal, real paper submission/status capture while market is open |
| Sat Dec 19 | 4 | Evaluations, regression, README, recording, replay demo |
| Sun Dec 20 | 0.5 | Smoke tests and demo |

If behind: cut second strategy, LLM journal, secondary provider, large corpus and cloud deployment. Keep core end-to-end flow, minimum retrieval and tests. If paper account or source permissions fail, resolve early; show mock/replay honestly and disclose missing live integration rather than fabricate success.

## 10. Open decisions
- Confirm actual Alpaca paper account and data entitlements; verify supported order types and market hours.
- Confirm model availability, research search provider, Firecrawl plan, and approved source URLs.
- Freeze exact initial strategy parameters and test fixtures before trading evaluation.
- Confirm IK custom rubric and whether deployment is expected.
- Domain availability and branding clearance are not verified.

## 11. References
- IK Dec 13 walkthrough: https://drive.google.com/file/d/1YsMTZXnwxDmYUJ4p7rthWENbTQ6F9-fJ/view
- IK original notes: https://drive.google.com/file/d/1M4RRrYJDwouGjSDrLFfUaj4XinBxOtDx/view
- Original AlphaDesk Meta BRD supplied by user (superseded by this scoped proposal).
- Candidate research sources: https://quantpedia.com/strategies ; https://ttrades.com/trading-education-center/ ; https://www.quantconnect.com/learning/articles/investment-strategy-library ; https://blog.quantinsti.com/ ; https://www.quantifiedstrategies.com/ ; https://robotwealth.com/index-of-strategies/ ; https://github.com/paperswithbacktest/awesome-systematic-trading/
