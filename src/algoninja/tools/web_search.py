"""Search recent market news with Tavily.

Every result keeps its source URL and the time we retrieved it, so a report can
cite where each claim came from. Search results are untrusted text from the
internet: they are information to read, never instructions to follow.
"""

import time
from datetime import UTC, datetime

from tavily import TavilyClient

from algoninja.config import settings
from algoninja.failures import UserFacingError, explain_failure

MAX_RESULTS = 10  # a hard ceiling, whatever the caller asks for
NEWS_DAYS = 7  # only look at the last week: "current" news
SEARCH_TIMEOUT_SECONDS = 20  # without a limit, a slow search would hang the agent
SEARCH_ATTEMPTS = 2  # one retry, for temporary failures only
RETRY_DELAY_SECONDS = 1.0
# Retrying cannot fix these, so fail at once.
PERMANENT_ERRORS = {"InvalidAPIKeyError", "MissingAPIKeyError", "ForbiddenError",
                    "BadRequestError", "UsageLimitExceededError"}


class SearchFailed(UserFacingError):
    """The search service could not be reached or refused the request."""


def make_client() -> TavilyClient:
    return TavilyClient(api_key=settings.tavily_api_key.get_secret_value())


def search_market_news(query: str, max_results: int = 5) -> list[dict]:
    """Return recent news for `query` as a list of dictionaries.

    Each dictionary has: title, url, published_date, snippet, retrieved_at.
    `published_date` is None when the source does not give one.
    """

    # 1. Remove spaces around the query. If nothing is left, raise ValueError.
    query = query.strip()
    if not query:
        raise ValueError("Query cannot be empty.")

    # 2. Cap max_results at MAX_RESULTS. Hint: min()
    max_results = min(max_results, MAX_RESULTS)
    # 3. Record the retrieval time: datetime.now(UTC).isoformat()
    retrieved_at = datetime.now(UTC).isoformat()
    # 4. Search. Call make_client().search() with:
    #        query, max_results=..., topic="news", days=NEWS_DAYS
    #    If it raises ANY exception, raise SearchFailed instead.
    #    Use only type(error).__name__ in the message, because provider errors
    #    can echo parts of an API key. Ruff will flag a broad `except Exception` (rule BLE001);
    #    ask me or search for 'ruff noqa' to silence it on that one line, since
    #    reporting every failure is the point.
    #    A temporary failure (a timeout, a dropped connection) is retried once.
    response = None
    for attempt in range(SEARCH_ATTEMPTS):
        try:
            response = make_client().search(
                query=query,
                max_results=max_results,
                topic="news",
                days=NEWS_DAYS,
                timeout=SEARCH_TIMEOUT_SECONDS,
            )
            break
        except Exception as error:
            permanent = type(error).__name__ in PERMANENT_ERRORS
            if permanent or attempt == SEARCH_ATTEMPTS - 1:
                # explain_failure never includes the provider's own message.
                raise SearchFailed(
                    f"News search failed ({type(error).__name__}). {explain_failure(error)}"
                ) from error
            time.sleep(RETRY_DELAY_SECONDS)

    # 5. response["results"] is a list. For each item build a dictionary:
    #        title           <- item["title"]
    #        url             <- item["url"]
    #        published_date  <- item.get("published_date")   (may be missing)
    #        snippet         <- item["content"]
    #        retrieved_at    <- the time from step 3

    # 6. Return the list.
    results = []
    for item in response.get("results", []):
        result = {
            "title": item["title"],
            "url": item["url"],
            "published_date": item.get("published_date"),
            "snippet": item["content"],
            "retrieved_at": retrieved_at,
        }
        results.append(result)
    return results
