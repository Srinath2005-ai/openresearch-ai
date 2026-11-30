"""Integration tests for PubMed search through the FastAPI boundary."""

import asyncio

import httpx

from openresearch.api.app import create_app
from openresearch.contracts.identity import VerifiedExternalIdentity
from openresearch.literature.pubmed import PubMedClient


def attach_test_identity(app) -> None:
    if getattr(app.state, "_test_identity_middleware", False):
        return
    user, _workspace = app.state.identity_store.provision_verified_identity(
        VerifiedExternalIdentity(
            issuer="https://test-idp.local/realms/openresearch",
            subject="literature-plugin-test-user",
            display_name="Literature Plugin Test User",
        )
    )
    principal = app.state.identity_store.load_principal(user.user_id)

    @app.middleware("http")
    async def attach_principal(request, call_next):
        request.state.authenticated_principal = principal
        return await call_next(request)

    app.state._test_identity_middleware = True


def request_api(app, method: str, path: str):
    """Make an in-process ASGI request without Starlette's deprecated TestClient."""

    attach_test_identity(app)

    async def send_request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://openresearch.test",
        ) as client:
            return await client.request(method, path)

    return asyncio.run(send_request())


def test_pubmed_search_endpoint_returns_metadata_candidates_only(tmp_path) -> None:
    def ncbi_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/esearch.fcgi"):
            return httpx.Response(
                200,
                json={"esearchresult": {"count": "1", "idlist": ["12345"]}},
            )
        return httpx.Response(
            200,
            json={
                "result": {
                    "uids": ["12345"],
                    "12345": {
                        "title": "An example PubMed article",
                        "pubdate": "2025",
                        "authors": [{"name": "Example Author"}],
                        "articleids": [{"idtype": "doi", "value": "10.1234/example"}],
                        "fulljournalname": "Example Journal",
                    },
                }
            },
        )

    pubmed_client = PubMedClient(
        transport=httpx.MockTransport(ncbi_handler),
        minimum_request_interval=0.001,
    )
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "api.sqlite3",
        pubmed_client=pubmed_client,
    )

    response = request_api(
        app,
        "GET",
        "/api/v1/literature/pubmed/search?query=OSMR%20schizophrenia&limit=5",
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_results"] == 1
    assert payload["results"][0]["pmid"] == "12345"
    assert payload["results"][0]["title"] == "An example PubMed article"
    assert "abstract" not in payload["results"][0]
    assert "full_text" not in payload["results"][0]


def test_pubmed_search_endpoint_rejects_too_short_query(tmp_path) -> None:
    app = create_app(load_from_environment=False, database_path=tmp_path / "api.sqlite3")

    response = request_api(
        app,
        "GET",
        "/api/v1/literature/pubmed/search?query=%20%20%20",
    )

    assert response.status_code == 422


def test_literature_plugin_search_uses_the_shared_pubmed_client(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv(
        "OPENRESEARCH_ENABLED_PLUGINS",
        "openresearch.literature-search",
    )

    def ncbi_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/esearch.fcgi"):
            return httpx.Response(
                200,
                json={"esearchresult": {"count": "1", "idlist": ["24680"]}},
            )
        return httpx.Response(
            200,
            json={
                "result": {
                    "uids": ["24680"],
                    "24680": {
                        "title": "Plugin integrated PubMed article",
                        "pubdate": "2026",
                        "authors": [{"name": "Research Author"}],
                        "articleids": [{"idtype": "doi", "value": "10.1234/plugin.test"}],
                        "fulljournalname": "Research Journal",
                    },
                }
            },
        )

    client = PubMedClient(
        transport=httpx.MockTransport(ncbi_handler),
        minimum_request_interval=0.001,
    )
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "plugin.sqlite3",
        pubmed_client=client,
    )

    response = request_api(
        app,
        "GET",
        "/api/v1/plugins/openresearch.literature-search/search?query=OSMR%20schizophrenia",
    )

    assert response.status_code == 200
    assert response.json()["results"][0]["pmid"] == "24680"
    assert response.json()["results"][0]["title"] == "Plugin integrated PubMed article"
