"""Integration tests for the first FastAPI application slice."""

from fastapi.testclient import TestClient

from openresearch.agents.research_planner import ResearchPlanner
from openresearch.api.app import create_app


class StubModel:
    async def complete_json(self, *, system_prompt, user_prompt, response_model):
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


def test_health_reports_model_and_execution_readiness() -> None:
    client = TestClient(create_app(planner=ResearchPlanner(StubModel())))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "llm_configured": True,
        "scientific_execution_enabled": False,
    }


def test_plan_endpoint_returns_structured_plan_without_tool_execution() -> None:
    client = TestClient(create_app(planner=ResearchPlanner(StubModel())))

    response = client.post(
        "/api/v1/research/plans",
        json={"question": "Investigate the sample research question."},
    )

    assert response.status_code == 200
    assert response.json()["steps"][0]["title"] == "Inspect the provided evidence"


def test_plan_endpoint_fails_clearly_when_model_is_not_configured() -> None:
    client = TestClient(create_app(load_from_environment=False))

    response = client.post(
        "/api/v1/research/plans",
        json={"question": "Investigate the sample research question."},
    )

    assert response.status_code == 503
    assert "OPENRESEARCH_LLM_BASE_URL" in response.json()["detail"]
