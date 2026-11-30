from fastapi import FastAPI
from fastapi.testclient import TestClient

from openresearch.contracts.datasets import GeoDataset, GeoSearchResponse
from openresearch.plugins.builtin.transcriptomics.routes import router


class FakeGeoClient:
    async def search(self, query: str, *, limit: int = 20) -> GeoSearchResponse:
        return GeoSearchResponse(
            query=query,
            total_results=1,
            results=[
                GeoDataset(
                    accession="GSE12345",
                    title="Example expression series",
                    summary="Public dataset metadata only.",
                    organism="Homo sapiens",
                    sample_count=8,
                    publication_date="2024",
                    platform_ids=["GPL1"],
                    record_url="https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE12345",
                    series_matrix_url="https://example.org/GSE12345_matrix.txt.gz",
                )
            ],
        )


def test_geo_search_returns_series_metadata() -> None:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/plugins/openresearch.transcriptomics")
    app.state.geo_client = FakeGeoClient()

    response = TestClient(app).get(
        "/api/v1/plugins/openresearch.transcriptomics/geo/search",
        params={"query": "example series"},
    )

    assert response.status_code == 200
    item = response.json()["results"][0]
    assert item["accession"] == "GSE12345"
    assert item["sample_count"] == 8
