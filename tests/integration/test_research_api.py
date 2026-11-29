"""Integration tests for the first FastAPI application slice."""

import asyncio

import httpx

from openresearch.agents.research_planner import ResearchPlanner
from openresearch.api.app import create_app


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
