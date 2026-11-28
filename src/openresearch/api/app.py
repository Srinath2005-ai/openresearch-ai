"""FastAPI application for research planning and the local evidence ledger."""

import os
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, ConfigDict

from openresearch.agents.research_planner import ResearchPlanner
from openresearch.contracts.evidence import (
    EvidenceInput,
    EvidenceRecord,
    EvidenceReviewEvent,
    EvidenceReviewRequest,
    ResearchCaseInput,
    ResearchCaseRecord,
    ReviewStatus,
    SourceInput,
    SourceRecord,
)
from openresearch.contracts.literature import PubMedSearchResponse
from openresearch.contracts.research import ResearchPlan, ResearchRequest
from openresearch.llm.openai_compatible import (
    ModelConfigurationError,
    ModelGatewayError,
    OpenAICompatibleChatModel,
)
from openresearch.literature.pubmed import PubMedClient, PubMedError
from openresearch.storage.evidence import (
    DuplicateSourceError,
    EvidenceNotFoundError,
    ResearchCaseNotFoundError,
    SourceNotFoundError,
    SQLiteEvidenceStore,
)


class HealthResponse(BaseModel):
    """Runtime readiness information."""

    model_config = ConfigDict(extra="forbid")

    status: str
    llm_configured: bool
    evidence_ledger_enabled: bool
    pubmed_search_enabled: bool
    scientific_execution_enabled: bool


def create_app(
    planner: ResearchPlanner | None = None,
    *,
    evidence_store: SQLiteEvidenceStore | None = None,
    pubmed_client: PubMedClient | None = None,
    database_path: str | Path | None = None,
    load_from_environment: bool = True,
) -> FastAPI:
    """Create an application with injectable model and persistence dependencies."""
    configured_planner = planner
    if configured_planner is None and load_from_environment:
        try:
            model = OpenAICompatibleChatModel.from_env()
        except ModelConfigurationError:
            model = None
        if model is not None:
            configured_planner = ResearchPlanner(model)

    configured_store = evidence_store
    if configured_store is None:
        configured_path = database_path or os.getenv(
            "OPENRESEARCH_DATABASE_PATH",
            "data/openresearch.sqlite3",
        )
        configured_store = SQLiteEvidenceStore(configured_path)

    app = FastAPI(
        title="OpenResearch AI API",
        version="0.2.0",
        description=(
            "Local-development research planning and source/evidence ledger API. "
            "Scientific tool execution is not enabled."
        ),
    )
    app.state.planner = configured_planner
    app.state.evidence_store = configured_store
    app.state.pubmed_client = pubmed_client or PubMedClient.from_env()

    @app.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        """Report API status and whether planning and evidence persistence are available."""
        return HealthResponse(
            status="ok",
            llm_configured=app.state.planner is not None,
            evidence_ledger_enabled=True,
            pubmed_search_enabled=True,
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

    @app.get(
        "/api/v1/literature/pubmed/search",
        response_model=PubMedSearchResponse,
    )
    async def search_pubmed(
        query: str = Query(min_length=3, max_length=500),
        limit: int = Query(default=20, ge=1, le=50),
    ) -> PubMedSearchResponse:
        """Search PubMed metadata; results are candidates and are not saved automatically."""
        try:
            return await app.state.pubmed_client.search(query, max_results=limit)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except PubMedError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post(
        "/api/v1/research/cases",
        response_model=ResearchCaseRecord,
        status_code=201,
    )
    def create_research_case(request: ResearchCaseInput) -> ResearchCaseRecord:
        """Persist a research question as a case for organizing evidence."""
        return app.state.evidence_store.create_case(request)

    @app.get(
        "/api/v1/research/cases",
        response_model=list[ResearchCaseRecord],
    )
    def list_research_cases(
        limit: int = Query(default=100, ge=1, le=200),
    ) -> list[ResearchCaseRecord]:
        """List saved research cases."""
        return app.state.evidence_store.list_cases(limit=limit)

    @app.post(
        "/api/v1/research/sources",
        response_model=SourceRecord,
        status_code=201,
    )
    def create_source(request: SourceInput) -> SourceRecord:
        """Register bibliographic metadata; no external retrieval is performed."""
        try:
            return app.state.evidence_store.add_source(request)
        except DuplicateSourceError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get(
        "/api/v1/research/sources",
        response_model=list[SourceRecord],
    )
    def list_sources(
        limit: int = Query(default=100, ge=1, le=200),
    ) -> list[SourceRecord]:
        """List registered sources."""
        return app.state.evidence_store.list_sources(limit=limit)

    @app.post(
        "/api/v1/research/evidence",
        response_model=EvidenceRecord,
        status_code=201,
    )
    def create_evidence(request: EvidenceInput) -> EvidenceRecord:
        """Create a paraphrased evidence claim linked to one case and one source."""
        try:
            return app.state.evidence_store.add_evidence(request)
        except ResearchCaseNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except SourceNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get(
        "/api/v1/research/evidence",
        response_model=list[EvidenceRecord],
    )
    def list_evidence(
        research_id: UUID | None = None,
        source_id: UUID | None = None,
        review_status: ReviewStatus | None = None,
        limit: int = Query(default=100, ge=1, le=200),
    ) -> list[EvidenceRecord]:
        """List evidence records with optional research-case/source/status filters."""
        return app.state.evidence_store.list_evidence(
            research_id=research_id,
            source_id=source_id,
            review_status=review_status,
            limit=limit,
        )

    @app.post(
        "/api/v1/research/evidence/{evidence_id}/review",
        response_model=EvidenceRecord,
    )
    def review_evidence(
        evidence_id: UUID,
        request: EvidenceReviewRequest,
    ) -> EvidenceRecord:
        """Record a review decision and append it to the review history."""
        try:
            return app.state.evidence_store.review_evidence(evidence_id, request)
        except EvidenceNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get(
        "/api/v1/research/evidence/{evidence_id}/reviews",
        response_model=list[EvidenceReviewEvent],
    )
    def list_evidence_reviews(evidence_id: UUID) -> list[EvidenceReviewEvent]:
        """Return the append-only review event history for one evidence record."""
        if app.state.evidence_store.get_evidence(evidence_id) is None:
            raise HTTPException(
                status_code=404,
                detail=f"Evidence {evidence_id} does not exist",
            )
        return app.state.evidence_store.list_review_events(evidence_id)

    return app


app = create_app()
