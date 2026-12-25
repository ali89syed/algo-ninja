"""Live research-grounding evaluation for the Market Research agent (OpenAI + Tavily).

For each symbol the real Deep Agents researcher runs once. Every news search it makes is
recorded, so the report can be checked against what the agent actually saw:
- citation precision: share of URLs cited in the report that the searches returned
  (a cited URL that never came back from a search is ungrounded, possibly invented);
- claim support: share of the report's claims the judge finds supported by the recorded
  search results (title + snippet). Snippets are short, so this is a lower bound.
"""
import asyncio
import re
from unittest.mock import patch

from judge import faithfulness

from algoninja.agents import market_research
from algoninja.agents.assistant import message_text
from algoninja.failures import RESEARCH_TIMEOUT_SECONDS, with_deadline

SYMBOLS = ["AAPL", "NVDA", "SPY"]
URL = re.compile(r"https?://[^\s<>\"'\)\]]+")


def normalize_url(url):
    url = url.rstrip(".,;:!?*_`").split("#")[0]
    return url.rstrip("/").lower()


def cited_urls(report):
    return {normalize_url(url) for url in URL.findall(report)}


def results_text(results):
    return "\n\n".join(f"{r.get('title')} ({r.get('published_date')})\n{r.get('url')}\n"
                       f"{r.get('snippet')}" for r in results)


async def research(symbol, recorded):
    """Run the researcher once for this symbol, recording every search result it gets."""
    real_search = market_research.search_market_news

    def recording_search(query, max_results=5):
        results = real_search(query, max_results)
        recorded.extend(results)
        return results

    with patch.object(market_research, "search_market_news", recording_search):
        agent = market_research.build_market_research_agent()
        result = await with_deadline(
            agent.ainvoke({"messages": [{"role": "user", "content":
                          f"What are the recent market catalysts for {symbol}?"}]}),
            RESEARCH_TIMEOUT_SECONDS, f"Research on {symbol}")
    return message_text(result["messages"][-1].content).strip()


def evaluate(judge, symbols=SYMBOLS, run=research):
    rows = []
    for symbol in symbols:
        recorded = []
        try:
            report = asyncio.run(run(symbol, recorded))
            error = None
        except Exception as exc:  # noqa: BLE001 - a failed run is a result to report
            report, error = "", type(exc).__name__
        retrieved = {normalize_url(r["url"]) for r in recorded if r.get("url")}
        cited = cited_urls(report)
        verdict = judge(f"Recent market catalysts for {symbol}", results_text(recorded),
                        report) if report else None
        rows.append({"symbol": symbol, "error": error, "searched_results": len(recorded),
                     "cited": len(cited), "grounded_citations": len(cited & retrieved),
                     "ungrounded_citations": sorted(cited - retrieved),
                     "claim_support": faithfulness(verdict) if verdict else None,
                     "claims": len(verdict.claims) if verdict else 0,
                     "report_chars": len(report)})

    produced = [row for row in rows if row["report_chars"]]
    cited_total = sum(row["cited"] for row in produced)
    support = [row["claim_support"] for row in produced if row["claim_support"] is not None]
    metrics = {
        "symbols": len(rows),
        "reports_produced": len(produced),
        "reports_with_citations": sum(row["cited"] > 0 for row in produced),
        "citation_precision": (round(sum(r["grounded_citations"] for r in produced)
                                     / cited_total, 3) if cited_total else None),
        "mean_claim_support": round(sum(support) / len(support), 3) if support else None,
    }
    return {"metrics": metrics, "rows": rows}
