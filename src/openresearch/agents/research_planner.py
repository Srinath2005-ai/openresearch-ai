"""Structured research planning using a provider-neutral chat model."""

import json

from openresearch.contracts.research import ResearchPlan, ResearchRequest
from openresearch.llm.base import StructuredChatModel
from openresearch.llm.gateway import HybridModelGateway, ModelRequestContext

_SYSTEM_PROMPT = """You are the research-planning component of OpenResearch AI.

Create a cautious, practical research plan for the supplied scientific question.
Return only a JSON object matching the requested schema. Do not use Markdown fences.

Rules:
- Do not claim that any search, experiment, analysis, or scientific tool has run.
- Do not invent citations, datasets, measurements, or results.
- Separate established inputs from assumptions and missing information.
- State when a proposed method is unsuitable or needs expert review.
- Prefer staged methods with explicit inputs and observable outputs.
- Mark steps requiring human approval, external services, sensitive data, or
  substantial compute as approval_required=true and explain why.
- Do not emit shell commands, executable code, or arbitrary tool arguments.
- The result is a proposed plan only, not permission to execute it.
"""


class ResearchPlanner:
    """Generate validated research plans without executing scientific tools."""

    def __init__(self, model: StructuredChatModel) -> None:
        self._model = model

    async def create_plan(
        self,
        request: ResearchRequest,
        *,
        model_context: ModelRequestContext | None = None,
    ) -> ResearchPlan:
        """Generate one typed research plan under the case's trusted model policy."""
        user_prompt = json.dumps(
            request.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
        )
        schema_prompt = (
            _SYSTEM_PROMPT
            + "\nRequired JSON schema (follow this structure exactly):\n"
            + json.dumps(ResearchPlan.model_json_schema(), ensure_ascii=False, sort_keys=True)
        )
        if isinstance(self._model, HybridModelGateway):
            return await self._model.complete_json(
                system_prompt=schema_prompt,
                user_prompt=user_prompt,
                response_model=ResearchPlan,
                context=model_context,
            )
        return await self._model.complete_json(
            system_prompt=schema_prompt,
            user_prompt=user_prompt,
            response_model=ResearchPlan,
        )
