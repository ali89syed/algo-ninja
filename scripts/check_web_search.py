"""Run one live news search and show what comes back (uses your Tavily quota).

uv run python scripts/check_web_search.py
"""

from algoninja.tools.web_search import SearchFailed, search_market_news


def main() -> None:
    try:
        results = search_market_news("NVDA stock news", max_results=3)
    except SearchFailed as error:
        print("FAIL:", error)
        raise SystemExit(1) from error

    print(f"Got {len(results)} results\n")
    for result in results:
        print(result["title"])
        print("  url:       ", result["url"])
        print("  published: ", result["published_date"])
        print("  retrieved: ", result["retrieved_at"])
        print("  snippet:   ", result["snippet"][:120].replace("\n", " "), "...\n")


if __name__ == "__main__":
    main()
