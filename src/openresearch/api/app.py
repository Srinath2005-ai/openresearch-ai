"""FastAPI application for the first OpenResearch AI vertical slice."""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict

from openresearch.agents.research_planner import ResearchPlanner
from openresearch.contracts.research import ResearchPlan, ResearchRequest
from openresearch.llm.openai_compatible import (
    ModelConfigurationError,
    ModelGatewayError,
    OpenAICompatibleChatModel,
)


class HealthResponse(BaseModel):
    """Runtime readiness information."""

    model_config = ConfigDict(extra="forbid")

    status: str
    llm_configured: bool
    scientific_execution_enabled: bool


def create_app(
    planner: ResearchPlanner | None = None,
    *,
    load_from_environment: bool = True,
) -> FastAPI:
    """Create an application, allowing an injected or deliberately absent planner."""
    configured_planner = planner
    if configured_planner is None and load_from_environment:
        try:
            model = OpenAICompatibleChatModel.from_env()
        except ModelConfigurationError:
            model = None
        if model is not None:
            configured_planner = ResearchPlanner(model)

    app = FastAPI(
        title="OpenResearch AI API",
        version="0.1.0",
        description=(
            "Local-development research intake and structured planning API. "
            "No scientific tool execution is enabled in this release."
        ),
    )
    app.state.planner = configured_planner

    @app.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        """Report API status and whether model planning is configured."""
        return HealthResponse(
            status="ok",
            llm_configured=app.state.planner is not None,
            scientific_execution_enabled=False,
        )

    @app.post("/api/v1/research/plans", response_model=ResearchPlan)
    async def create_research_plan(request: ResearchRequest) -> ResearchPlan:
        """Generate a proposed research plan; this endpoint never executes tools."""
        active_planner: ResearchPlanner | None = app.state.planner
        if active_planner is None:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Research planning is not configured. Set "
                    "OPENRESEARCH_LLM_BASE_URL and OPENRESEARCH_LLM_MODEL."
                ),
            )
        try:
            return await active_planner.create_plan(request)
        except ModelGatewayError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    return app


app = create_app()
