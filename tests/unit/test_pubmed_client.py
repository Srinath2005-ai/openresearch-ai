"""Tests for bounded PubMed metadata search via NCBI E-utilities."""

import asyncio

import httpx
import pytest

from openresearch.literature.pubmed import PubMedClient, PubMedError


def run(coroutine):
    """Run one async test operation."""
    return asyncio.run(coroutine)


def test_search_returns_metadata_and_uses_ncbi_parameters() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path.endswith("/esearch.fcgi"):
            return httpx.Response(
                200,
                json={
                    "esearchresult": {
                        "count": "3",
                        "idlist": ["12345", "67890"],
                    }
                },
            )
        if request.url.path.endswith("/esummary.fcgi"):
            return httpx.Response(
                200,
                json={
                    "result": {
                        "uids": ["12345", "67890"],
                        "12345": {
                            "title": "A study of a biological pathway",
                            "pubdate": "2024 Jan",
                            "authors": [{"name": "A. Author"}],
                            "articleids": [
                                {"idtype": "pubmed", "value": "12345"},
                                {"idtype": "doi", "value": "10.1234/example.1"},
                            ],
                            "fulljournalname": "Example Journal",
                        },
                        "67890": {
                            "title": "A second research article",
                            "pubdate": "2022",
                            "authors": [{"name": "B. Researcher"}],
                            "articleids": [],
                            "source": "Another Journal",
                        },
                    }
                },
            )
        return httpx.Response(404)

    client = PubMedClient(
        api_key="test-key",
        email="researcher@example.org",
        transport=httpx.MockTransport(handler),
        minimum_request_interval=0.001,
    )
    result = run(client.search("OSMR schizophrenia", max_results=10))

    assert result.total_results == 3
    assert [article.pmid for article in result.results] == ["12345", "67890"]
    assert result.results[0].doi == "10.1234/example.1"
    assert result.results[0].publication_year == 2024
    assert result.results[0].authors == ["A. Author"]
    assert str(result.results[0].url) == "https://pubmed.ncbi.nlm.nih.gov/12345/"
    assert result.results[1].journal == "Another Journal"
    assert len(requests) == 2
    for request in requests:
        assert request.url.params["tool"] == "OpenResearchAI"
        assert request.url.params["email"] == "researcher@example.org"
        assert request.url.params["api_key"] == "test-key"


def test_search_does_not_request_summary_when_no_records_match() -> None:
    requested_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_paths.append(request.url.path)
        return httpx.Response(
            200,
            json={"esearchresult": {"count": "0", "idlist": []}},
        )

    client = PubMedClient(
        transport=httpx.MockTransport(handler),
        minimum_request_interval=0.001,
    )
    result = run(client.search("a query with no matching records"))

    assert result.total_results == 0
    assert result.results == []
    assert len(requested_paths) == 1
    assert requested_paths[0].endswith("/esearch.fcgi")


@pytest.mark.parametrize(
    ("query", "max_results"),
    [
        ("  ", 10),
        ("OSMR", 0),
        ("OSMR", 51),
    ],
)
def test_search_rejects_invalid_parameters(query: str, max_results: int) -> None:
    client = PubMedClient(minimum_request_interval=0.001)

    with pytest.raises(ValueError):
        run(client.search(query, max_results=max_results))


def test_search_reports_rate_limit_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429)

    client = PubMedClient(
        transport=httpx.MockTransport(handler),
        minimum_request_interval=0.001,
    )

    with pytest.raises(PubMedError, match="rate limit"):
        run(client.search("OSMR schizophrenia"))


def test_search_reports_unexpected_ncbi_payload() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"unexpected": {}})

    client = PubMedClient(
        transport=httpx.MockTransport(handler),
        minimum_request_interval=0.001,
    )

    with pytest.raises(PubMedError, match="unexpected ESearch"):
        run(client.search("OSMR schizophrenia"))
