"""Integration tests for research cases, sources, evidence, and review history."""

import asyncio

import httpx

from openresearch.api.app import create_app
from openresearch.contracts.identity import VerifiedExternalIdentity


def attach_test_identity(app) -> None:
    """Emulate a trusted identity adapter in API integration tests."""
    if getattr(app.state, "_test_identity_middleware", False):
        return
    user, _workspace = app.state.identity_store.provision_verified_identity(
        VerifiedExternalIdentity(
            issuer="https://test-idp.local/realms/openresearch",
            subject="integration-test-user",
            display_name="Integration Test User",
        )
    )
    principal = app.state.identity_store.load_principal(user.user_id)

    @app.middleware("http")
    async def attach_principal(request, call_next):
        request.state.authenticated_principal = principal
        return await call_next(request)

    app.state._test_identity_middleware = True



def request_api(app, method: str, path: str, payload: dict | None = None):
    """Make an in-process ASGI request without Starlette's deprecated TestClient."""
    attach_test_identity(app)

    async def send_request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://openresearch.test",
        ) as client:
            return await client.request(method, path, json=payload)

    return asyncio.run(send_request())


def test_evidence_ledger_api_lifecycle(tmp_path) -> None:
    app = create_app(load_from_environment=False, database_path=tmp_path / "api.sqlite3")

    case_response = request_api(
        app,
        "POST",
        "/api/v1/research/cases",
        {
            "question": "Investigate evidence for OSMR involvement in schizophrenia.",
            "discipline": "neuroscience",
            "constraints": ["Do not equate association with causality."],
        },
    )
    assert case_response.status_code == 201
    research_id = case_response.json()["research_id"]

    source_response = request_api(
        app,
        "POST",
        "/api/v1/research/sources",
        {
            "source_type": "journal_article",
            "title": "A study of a biological pathway",
            "authors": ["Example Author"],
            "publication_year": 2024,
            "doi": "10.1234/example.001",
            "access_level": "abstract",
        },
    )
    assert source_response.status_code == 201
    source_id = source_response.json()["source_id"]

    evidence_response = request_api(
        app,
        "POST",
        "/api/v1/research/evidence",
        {
            "research_id": research_id,
            "source_id": source_id,
            "claim_text": "The study reports an association in the sampled population.",
            "claim_type": "association",
            "direction": "supports",
            "assessment_level": "moderate",
            "assessment_basis": "Observational design and limited sample size.",
            "study_design": "case-control",
            "organism_or_population": "Human participants",
            "limitations": ["The design does not establish causality."],
            "source_locator": "Abstract; Results section",
        },
    )
    assert evidence_response.status_code == 201
    evidence = evidence_response.json()
    assert evidence["review_status"] == "unreviewed"

    listed = request_api(
        app,
        "GET",
        f"/api/v1/research/evidence?research_id={research_id}",
    )
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    review_response = request_api(
        app,
        "POST",
        f"/api/v1/research/evidence/{evidence['evidence_id']}/review",
        {
            "status": "accepted",
            "note": "Source locator and paraphrase were checked.",
        },
    )
    assert review_response.status_code == 200
    assert review_response.json()["review_status"] == "accepted"

    history = request_api(
        app,
        "GET",
        f"/api/v1/research/evidence/{evidence['evidence_id']}/reviews",
    )
    assert history.status_code == 200
    assert history.json()[0]["new_status"] == "accepted"


def test_evidence_api_rejects_unknown_case_and_duplicate_doi(tmp_path) -> None:
    app = create_app(load_from_environment=False, database_path=tmp_path / "api.sqlite3")
    source_payload = {
        "source_type": "journal_article",
        "title": "A study of a biological pathway",
        "doi": "10.1234/example.001",
    }

    first = request_api(app, "POST", "/api/v1/research/sources", source_payload)
    assert first.status_code == 201
    duplicate = request_api(app, "POST", "/api/v1/research/sources", source_payload)
    assert duplicate.status_code == 409

    missing_case = request_api(
        app,
        "POST",
        "/api/v1/research/evidence",
        {
            "research_id": "00000000-0000-0000-0000-000000000001",
            "source_id": first.json()["source_id"],
            "claim_text": "A sufficiently long paraphrased scientific claim.",
            "claim_type": "observation",
            "direction": "unclear",
            "study_design": "not reported",
            "source_locator": "Abstract",
        },
    )
    assert missing_case.status_code == 404
