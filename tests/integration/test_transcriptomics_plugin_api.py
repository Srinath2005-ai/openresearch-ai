"""API integration test for GEO discovery through the Transcriptomics plugin."""

import asyncio

import httpx

from openresearch.api.app import create_app
from openresearch.contracts.identity import VerifiedExternalIdentity
from openresearch.datasets.geo import GeoClient


def attach_test_identity(app) -> None:
    if getattr(app.state, "_test_identity_middleware", False):
        return
    user, _workspace = app.state.identity_store.provision_verified_identity(
        VerifiedExternalIdentity(
            issuer="https://test-idp.local/realms/openresearch",
            subject="transcriptomics-plugin-test-user",
            display_name="Transcriptomics Plugin Test User",
        )
    )
    principal = app.state.identity_store.load_principal(user.user_id)

    @app.middleware("http")
    async def attach_principal(request, call_next):
        request.state.authenticated_principal = principal
        return await call_next(request)


    app.state._test_identity_middleware = True


def request_api(app, method: str, path: str):
    attach_test_identity(app)

    async def send_request():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://openresearch.test",
        ) as client:
            return await client.request(method, path)

    return asyncio.run(send_request())


def test_transcriptomics_plugin_returns_geo_series_metadata(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("OPENRESEARCH_ENABLED_PLUGINS", "openresearch.transcriptomics")

    def geo_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/esearch.fcgi"):
            return httpx.Response(
                200,
                json={"esearchresult": {"count": "1", "idlist": ["98765"]}},
            )
        if request.url.path.endswith("/esummary.fcgi"):
            return httpx.Response(
                200,
                json={
                    "result": {
                        "98765": {
                            "accession": "GSE12345",
                            "title": "OSMR expression in a test cohort",
                            "summary": "A GEO Series fixture for API integration testing.",
                            "taxon": "Homo sapiens",
                            "n_samples": "24",
                            "gpl": ["GPL123"],
                            "pubdate": "2025",
                        }
                    }
                },
            )
        return httpx.Response(404)

    geo_client = GeoClient(
        transport=httpx.MockTransport(geo_handler),
        minimum_request_interval=0.001,
    )
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "transcriptomics-plugin.sqlite3",
        geo_client=geo_client,
    )

    response = request_api(
        app,
        "GET",
        "/api/v1/plugins/openresearch.transcriptomics/geo/search?query=OSMR%20expression",
    )

    assert response.status_code == 200
    dataset = response.json()["results"][0]
    assert dataset["accession"] == "GSE12345"
    assert dataset["sample_count"] == 24
    assert dataset["platform_ids"] == ["GPL123"]
    assert dataset["series_matrix_url"].endswith("GSE12345_series_matrix.txt.gz")
