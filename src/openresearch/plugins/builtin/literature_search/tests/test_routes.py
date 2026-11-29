from fastapi import FastAPI
from fastapi.testclient import TestClient

from openresearch.contracts.literature import PubMedArticle, PubMedSearchResponse
from openresearch.plugins.builtin.literature_search.routes import router


class FakePubMedClient:
    async def search(self, query: str, *, max_results: int = 20) -> PubMedSearchResponse:
        return PubMedSearchResponse(
            query=query,
            total_results=1,
            results=[
                PubMedArticle(
                    pmid="12345",
                    title="A sample bibliographic record",
                    authors=["Author A"],
                    publication_year=2024,
                    doi=None,
                    journal="Journal of Tests",
                    url="https://pubmed.ncbi.nlm.nih.gov/12345/",
                )
            ],
        )

    async def fetch_abstract(self, pmid: str) -> dict:
        return {
            "pmid": pmid,
            "title": "A sample abstract",
            "abstract": "An abstract, not full text.",
            "authors": ["Author A"],
            "journal": "Journal of Tests",
            "publication_year": 2024,
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            "retrieved_at": "2026-11-29T12:00:00Z",
            "access_note": "PubMed abstract record only; not full text.",
        }


def test_pubmed_search_returns_metadata_candidates() -> None:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/plugins/openresearch.literature_search")
    app.state.pubmed_client = FakePubMedClient()

    response = TestClient(app).get(
        "/api/v1/plugins/openresearch.literature_search/search",
        params={"query": "sample study", "limit": 5},
    )

    assert response.status_code == 200
    assert response.json()["results"][0]["pmid"] == "12345"
    assert response.json()["total_results"] == 1


def test_pubmed_abstract_route_is_explicitly_not_full_text() -> None:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/plugins/openresearch.literature_search")
    app.state.pubmed_client = FakePubMedClient()

    response = TestClient(app).get(
        "/api/v1/plugins/openresearch.literature_search/12345/abstract"
    )

    assert response.status_code == 200
    assert "not full text" in response.json()["access_note"].lower()
