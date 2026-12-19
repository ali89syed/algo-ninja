"""search_market_news, tested with a fake Tavily so no network or key is needed."""

import pytest

from algoninja.tools import web_search


class FakeTavily:
    """Remembers what it was asked and returns a canned response."""

    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def search(self, query, **options):
        self.calls.append((query, options))
        if self.error:
            raise self.error
        return self.response


def use_fake(monkeypatch, fake):
    monkeypatch.setattr(web_search, "make_client", lambda: fake)


def test_results_are_reshaped_and_stamped(monkeypatch):
    fake = FakeTavily(
        {
            "results": [
                {
                    "title": "Nvidia jumps",
                    "url": "https://example.com/a",
                    "content": "Shares rose.",
                    "published_date": "Wed, 16 Dec 2026 00:00:00 GMT",
                    "score": 0.9,
                },
                {"title": "No date", "url": "https://example.com/b", "content": "Text."},
            ]
        }
    )
    use_fake(monkeypatch, fake)

    results = web_search.search_market_news("  NVDA news  ", max_results=2)

    assert fake.calls[0][0] == "NVDA news"
    assert fake.calls[0][1]["topic"] == "news"
    assert fake.calls[0][1]["days"] == web_search.NEWS_DAYS
    assert results[0]["title"] == "Nvidia jumps"
    assert results[0]["url"] == "https://example.com/a"
    assert results[0]["snippet"] == "Shares rose."
    assert results[0]["published_date"] == "Wed, 16 Dec 2026 00:00:00 GMT"
    assert results[1]["published_date"] is None
    assert results[0]["retrieved_at"]  # an ISO timestamp
    assert "score" not in results[0]


def test_result_count_is_capped(monkeypatch):
    fake = FakeTavily({"results": []})
    use_fake(monkeypatch, fake)

    web_search.search_market_news("AAPL", max_results=500)

    assert fake.calls[0][1]["max_results"] == web_search.MAX_RESULTS


def test_empty_query_is_rejected(monkeypatch):
    use_fake(monkeypatch, FakeTavily({"results": []}))

    with pytest.raises(ValueError):
        web_search.search_market_news("   ")


def test_provider_failure_is_reported_without_its_message(monkeypatch):
    use_fake(monkeypatch, FakeTavily(error=RuntimeError("bad key tvly-SECRET")))

    with pytest.raises(web_search.SearchFailed) as problem:
        web_search.search_market_news("AAPL")

    assert "RuntimeError" in str(problem.value)
    assert "SECRET" not in str(problem.value)
