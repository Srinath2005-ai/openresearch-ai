"""Integration tests for the first FastAPI application slice."""

import asyncio

import httpx

from openresearch.agents.research_planner import ResearchPlanner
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


class StubModel:
    """Deterministic chat model for API integration tests."""

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model,
    ):
        return response_model.model_validate(
            {
                "summary": "A test plan for validating the API integration.",
                "steps": [
                    {
                        "title": "Inspect the provided evidence",
                        "objective": "Determine whether the required inputs are available.",
                        "method": "Check the supplied materials against a declared evidence scope.",
                        "inputs_needed": ["Research question"],
                        "expected_outputs": ["Input inventory"],
                        "approval_required": False,
                        "approval_reason": None,
                    }
                ],
                "assumptions": [],
                "risks": [],
                "limitations": ["No scientific tools are invoked by this endpoint."],
                "questions_for_researcher": [],
            }
        )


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


def test_health_reports_model_and_execution_readiness() -> None:
    app = create_app(planner=ResearchPlanner(StubModel()), load_from_environment=False)

    response = request_api(app, "GET", "/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "llm_configured": True,
        "evidence_ledger_enabled": True,
        "pubmed_search_enabled": True,
        "voice_configured": False,
        "execution_workflows_available": True,
        "execution_requires_human_approval": True,
        "scientific_execution_enabled": False,
    }


def test_plan_endpoint_returns_structured_plan_without_tool_execution() -> None:
    app = create_app(planner=ResearchPlanner(StubModel()))

    response = request_api(
        app,
        "POST",
        "/api/v1/research/plans",
        {"question": "Investigate the sample research question."},
    )

    assert response.status_code == 200
    assert response.json()["steps"][0]["title"] == "Inspect the provided evidence"


def test_plan_endpoint_fails_clearly_when_model_is_not_configured() -> None:
    app = create_app(load_from_environment=False)

    response = request_api(
        app,
        "POST",
        "/api/v1/research/plans",
        {"question": "Investigate the sample research question."},
    )

    assert response.status_code == 503
    assert "OPENRESEARCH_LLM_BASE_URL" in response.json()["detail"]


def test_research_case_cannot_set_cloud_policy_from_public_request() -> None:
    app = create_app(load_from_environment=False)

    response = request_api(
        app,
        "POST",
        "/api/v1/research/cases",
        {
            "question": "Investigate evidence for a hypothetical pathway in disease.",
            "model_data_policy": "cloud_allowed",
        },
    )

    assert response.status_code == 422


def test_unreviewed_evidence_classification_can_be_corrected_with_audit_history(tmp_path) -> None:
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "evidence-amendment.sqlite3",
    )

    case_response = request_api(
        app,
        "POST",
        "/api/v1/research/cases",
        {"question": "Investigate evidence for OSMR in schizophrenia."},
    )
    research_id = case_response.json()["research_id"]
    source_response = request_api(
        app,
        "POST",
        "/api/v1/research/sources",
        {
            "source_type": "journal_article",
            "title": "A study of OSMR expression",
            "pmid": "24744400",
            "access_level": "metadata_only",
        },
    )
    evidence_response = request_api(
        app,
        "POST",
        "/api/v1/research/evidence",
        {
            "research_id": research_id,
            "source_id": source_response.json()["source_id"],
            "claim_text": "OSMR expression was elevated in a defined subgroup.",
            "claim_type": "observation",
            "direction": "supports",
            "study_design": "Human postmortem RNA-seq subgroup analysis",
            "source_locator": "Full-text results table; OSMR row",
            "limitations": ["Small subgroup; nominal result did not survive correction."],
        },
    )
    evidence_id = evidence_response.json()["evidence_id"]

    amendment = request_api(
        app,
        "PATCH",
        f"/api/v1/research/evidence/{evidence_id}/classification",
        {
            "claim_type": "association",
            "note": "Corrected because the claim describes a subgroup-level association.",
        },
    )

    assert amendment.status_code == 200
    assert amendment.json()["claim_type"] == "association"
    assert amendment.json()["review_status"] == "unreviewed"

    history = request_api(
        app,
        "GET",
        f"/api/v1/research/evidence/{evidence_id}/classification-amendments",
    )
    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["previous_claim_type"] == "observation"
    assert history.json()[0]["new_claim_type"] == "association"


def test_sensitive_api_routes_fail_closed_without_an_identity(tmp_path) -> None:
    from fastapi.testclient import TestClient

    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "unauthenticated-api.sqlite3",
    )
    response = TestClient(app).get("/api/v1/research/cases")

    assert response.status_code == 503
    assert "authentication is not configured" in response.json()["detail"].lower()
