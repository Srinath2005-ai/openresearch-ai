"""Tests for the research planning service."""

import asyncio

import pytest

from openresearch.agents.research_planner import ResearchPlanner
from openresearch.contracts.research import ResearchPlan, ResearchRequest


class StubModel:
    """Deterministic structured model used to test planner integration."""

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[ResearchPlan],
    ) -> ResearchPlan:
        assert "Do not claim that any search" in system_prompt
        assert "Required JSON schema" in system_prompt
        assert '"summary"' in system_prompt
        assert '"steps"' in system_prompt
        assert "Investigate this test question carefully." in user_prompt
        assert "Required JSON schema" not in user_prompt
        return response_model.model_validate(
            {
                "summary": "A staged plan to investigate the supplied test question.",
                "steps": [
                    {
                        "title": "Define the evidence scope",
                        "objective": "Clarify the specific claim and relevant evidence.",
                        "method": "Define inclusion criteria and identify missing inputs.",
                        "inputs_needed": ["Research question"],
                        "expected_outputs": ["Scope statement"],
                        "approval_required": False,
                        "approval_reason": None,
                    }
                ],
                "assumptions": [],
                "risks": ["The evidence base may be incomplete."],
                "limitations": ["A plan does not establish a scientific conclusion."],
                "questions_for_researcher": [],
            }
        )


def test_planner_returns_validated_research_plan() -> None:
    planner = ResearchPlanner(StubModel())
    request = ResearchRequest(question="Investigate this test question carefully.")

    plan = asyncio.run(planner.create_plan(request))

    assert isinstance(plan, ResearchPlan)
    assert len(plan.steps) == 1
    assert plan.steps[0].approval_required is False


def test_research_request_rejects_extra_fields_and_short_questions() -> None:
    with pytest.raises(ValueError):
        ResearchRequest(question="Too short")

    with pytest.raises(ValueError):
        ResearchRequest(
            question="A sufficiently long research question?",
            unsafe_shell_command="echo unsafe",
        )
