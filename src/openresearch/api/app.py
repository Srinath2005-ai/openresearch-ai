"""FastAPI application for research planning and the local evidence ledger."""

import os
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict
from starlette.concurrency import run_in_threadpool

from openresearch.agents.conversation import ResearchConversationAgent
from openresearch.agents.research_planner import ResearchPlanner
from openresearch.contracts.analysis import PathwayEnrichmentRequest
from openresearch.contracts.docking import DockingRequest
from openresearch.contracts.execution import (
    ApprovalRequest,
    ConversationCreate,
    ConversationMessageInput,
    ResearchRunInput,
    ResearchRunRecord,
    SpeechRequest,
)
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
from openresearch.contracts.literature import PubMedAbstract, PubMedSearchResponse
from openresearch.contracts.research import ResearchPlan, ResearchRequest
from openresearch.literature.pubmed import PubMedClient, PubMedError
from openresearch.datasets.geo import GeoClient, GeoError
from openresearch.structure.protein import ProteinStructureClient, ProteinStructureError
from openresearch.omics.deseq2 import OmicsDependencyError, OmicsInputError, run_deseq2
from openresearch.omics.pathways import (
    PathwayAnalysisError,
    PathwayDependencyError,
    run_enrichr,
)
from openresearch.docking.vina import (
    AutoDockVinaDockerExecutor,
    DockingConfigurationError,
    DockingExecutionError,
)
from openresearch.reports.generator import build_research_report
from openresearch.llm.openai_compatible import (
    ModelConfigurationError,
    ModelGatewayError,
    OpenAICompatibleChatModel,
)
from openresearch.storage.execution import (
    SQLiteExecutionStore,
    WorkflowConflictError,
    WorkflowNotFoundError,
)
from openresearch.storage.artifacts import ArtifactStorageError, ArtifactWorkspace
from openresearch.storage.evidence import (
    DuplicateSourceError,
    EvidenceNotFoundError,
    ResearchCaseNotFoundError,
    SourceNotFoundError,
    SQLiteEvidenceStore,
)
from openresearch.voice.openai_compatible import (
    OpenAICompatibleVoice,
    VoiceGatewayError,
)


class HealthResponse(BaseModel):
    """Runtime readiness information."""

    model_config = ConfigDict(extra="forbid")

    status: str
    llm_configured: bool
    evidence_ledger_enabled: bool
    pubmed_search_enabled: bool
    voice_configured: bool
    scientific_execution_enabled: bool


def create_app(
    planner: ResearchPlanner | None = None,
    *,
    evidence_store: SQLiteEvidenceStore | None = None,
    pubmed_client: PubMedClient | None = None,
    execution_store: SQLiteExecutionStore | None = None,
    conversation_agent: ResearchConversationAgent | None = None,
    voice_service: OpenAICompatibleVoice | None = None,
    geo_client: GeoClient | None = None,
    protein_client: ProteinStructureClient | None = None,
    artifact_workspace: ArtifactWorkspace | None = None,
    database_path: str | Path | None = None,
    load_from_environment: bool = True,
) -> FastAPI:
    """Create an application with injectable model and persistence dependencies."""
    configured_planner = planner
    configured_model = None
    if load_from_environment:
        try:
            configured_model = OpenAICompatibleChatModel.from_env()
        except ModelConfigurationError:
            configured_model = None
    if configured_planner is None and configured_model is not None:
        configured_planner = ResearchPlanner(configured_model)

    configured_conversation_agent = conversation_agent
    if configured_conversation_agent is None and configured_model is not None:
        configured_conversation_agent = ResearchConversationAgent(configured_model)

    configured_path = database_path or os.getenv(
        "OPENRESEARCH_DATABASE_PATH",
        "data/openresearch.sqlite3",
    )
    configured_store = evidence_store or SQLiteEvidenceStore(configured_path)

    app = FastAPI(
        title="OpenResearch AI API",
        version="0.2.0",
        description=(
            "Local-development research planning and source/evidence ledger API. "
            "Scientific tool execution is not enabled."
        ),
    )
    configured_execution_store = execution_store or SQLiteExecutionStore(configured_path)
    configured_workspace = artifact_workspace or ArtifactWorkspace(
        os.getenv("OPENRESEARCH_ARTIFACT_ROOT", "artifacts")
    )
    configured_geo = geo_client or GeoClient.from_env()
    configured_protein_client = protein_client or ProteinStructureClient.from_env()
    configured_voice = voice_service
    if configured_voice is None:
        try:
            configured_voice = OpenAICompatibleVoice.from_env()
        except (ValueError, TypeError):
            configured_voice = None

    app.state.planner = configured_planner
    app.state.conversation_agent = configured_conversation_agent
    app.state.evidence_store = configured_store
    app.state.execution_store = configured_execution_store
    app.state.pubmed_client = pubmed_client or PubMedClient.from_env()
    app.state.voice_service = configured_voice
    app.state.geo_client = configured_geo
    app.state.protein_client = configured_protein_client
    app.state.artifact_workspace = configured_workspace

    @app.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        """Report API status and whether planning and evidence persistence are available."""
        return HealthResponse(
            status="ok",
            llm_configured=app.state.planner is not None,
            evidence_ledger_enabled=True,
            pubmed_search_enabled=True,
            voice_configured=app.state.voice_service is not None,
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

    @app.post(
        "/api/v1/research/runs",
        status_code=201,
        response_model=ResearchRunRecord,
    )
    def create_research_run(request: ResearchRunInput):
        """Save a proposed plan as an auditable run with approval states."""
        cases = app.state.evidence_store.list_cases(limit=200)
        case = next(
            (item for item in cases if item.research_id == request.research_id),
            None,
        )
        if case is None:
            raise HTTPException(status_code=404, detail="Research case does not exist")
        if case.question != request.request.question:
            raise HTTPException(
                status_code=409,
                detail="Run question must match the saved research case question",
            )
        try:
            return app.state.execution_store.create_run(request)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/v1/research/runs")
    def list_research_runs(
        research_id: UUID | None = None,
        limit: int = Query(default=100, ge=1, le=200),
    ):
        return app.state.execution_store.list_runs(research_id=research_id, limit=limit)

    @app.get("/api/v1/research/runs/{run_id}")
    def get_research_run(run_id: UUID):
        try:
            return app.state.execution_store.get_run(run_id)
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/research/runs/{run_id}/steps/{step_id}/approval")
    def decide_step_approval(
        run_id: UUID,
        step_id: UUID,
        request: ApprovalRequest,
    ):
        try:
            return app.state.execution_store.decide_approval(run_id, step_id, request)
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except WorkflowConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/v1/research/runs/{run_id}/events")
    def list_run_events(run_id: UUID):
        try:
            return app.state.execution_store.list_events(run_id)
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/v1/research/runs/{run_id}/artifacts")
    def list_run_artifacts(run_id: UUID):
        try:
            return app.state.execution_store.list_artifacts(run_id)
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post(
        "/api/v1/conversations",
        status_code=201,
    )
    def create_conversation(request: ConversationCreate):
        if request.research_id is not None:
            cases = app.state.evidence_store.list_cases(limit=200)
            if not any(item.research_id == request.research_id for item in cases):
                raise HTTPException(status_code=404, detail="Research case does not exist")
        return app.state.execution_store.create_conversation(request)

    @app.get("/api/v1/conversations")
    def list_conversations(limit: int = Query(default=100, ge=1, le=200)):
        return app.state.execution_store.list_conversations(limit=limit)

    @app.get("/api/v1/conversations/{conversation_id}/messages")
    def list_conversation_messages(
        conversation_id: UUID,
        limit: int = Query(default=100, ge=1, le=200),
    ):
        try:
            return app.state.execution_store.list_messages(conversation_id, limit=limit)
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/conversations/{conversation_id}/messages")
    async def send_conversation_message(
        conversation_id: UUID,
        request: ConversationMessageInput,
    ):
        if app.state.conversation_agent is None:
            raise HTTPException(
                status_code=503,
                detail="Conversation model is not configured.",
            )
        try:
            conversation = app.state.execution_store.get_conversation(conversation_id)
            app.state.execution_store.add_message(
                conversation_id, "user", request.content, "text"
            )
            context = None
            if conversation.research_id is not None:
                cases = app.state.evidence_store.list_cases(limit=200)
                case = next(
                    (item for item in cases if item.research_id == conversation.research_id),
                    None,
                )
                if case is not None:
                    context = (
                        f"Research question: {case.question}\n"
                        f"Discipline: {case.discipline or 'not specified'}\n"
                        f"Context: {case.context or 'not supplied'}\n"
                        f"Constraints: {', '.join(case.constraints) or 'none supplied'}"
                    )
            messages = app.state.execution_store.list_chat_messages_for_model(
                conversation_id, limit=20
            )
            reply = await app.state.conversation_agent.reply(
                messages,
                research_context=context,
            )
            assistant_message = app.state.execution_store.add_message(
                conversation_id, "assistant", reply, "text"
            )
            return {"message": assistant_message}
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ModelGatewayError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/v1/voice/transcriptions")
    async def transcribe_voice(request: Request):
        if app.state.voice_service is None:
            raise HTTPException(
                status_code=503,
                detail="Voice input is not configured. Set OPENRESEARCH_AUDIO_BASE_URL and OPENRESEARCH_STT_MODEL.",
            )
        audio = await request.body()
        if len(audio) > 20 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Audio upload exceeds the 20 MB limit")
        try:
            text = await app.state.voice_service.transcribe(
                audio,
                filename=request.headers.get("x-audio-filename", "recording.wav"),
                content_type=request.headers.get("content-type", "audio/wav"),
            )
            return {"text": text}
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except VoiceGatewayError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/v1/voice/speech")
    async def synthesize_voice(request: SpeechRequest):
        if app.state.voice_service is None:
            raise HTTPException(status_code=503, detail="Voice output is not configured")
        try:
            audio = await app.state.voice_service.synthesize(request.text)
            return Response(content=audio, media_type="audio/mpeg")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except VoiceGatewayError as exc:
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

    @app.get(
        "/api/v1/literature/pubmed/{pmid}/abstract",
        response_model=PubMedAbstract,
    )
    async def fetch_pubmed_abstract(pmid: str) -> PubMedAbstract:
        """Retrieve a PubMed abstract record; this is not a full-text downloader."""
        try:
            return await app.state.pubmed_client.fetch_abstract(pmid)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except PubMedError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/v1/datasets/geo/search")
    async def search_geo(
        query: str = Query(min_length=3, max_length=500),
        limit: int = Query(default=20, ge=1, le=50),
    ):
        """Search GEO Series metadata. Search results are candidates, not quality ratings."""
        try:
            return await app.state.geo_client.search(query, limit=limit)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except GeoError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/v1/proteins/uniprot/search")
    async def search_uniprot(
        gene_symbol: str = Query(min_length=1, max_length=30),
        organism_id: int = Query(default=9606, gt=0),
        limit: int = Query(default=10, ge=1, le=25),
    ):
        """Resolve gene symbols to UniProt sequence records for human review."""
        try:
            return await app.state.protein_client.search_uniprot(
                gene_symbol,
                organism_id=organism_id,
                limit=limit,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ProteinStructureError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/v1/proteins/uniprot/{accession}")
    async def get_uniprot_protein(accession: str):
        try:
            return await app.state.protein_client.get_uniprot(accession)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ProteinStructureError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/v1/proteins/uniprot/{accession}/alphafold")
    async def get_alphafold_prediction(accession: str):
        """Retrieve prediction metadata; no docking suitability is inferred."""
        try:
            return await app.state.protein_client.get_alphafold_prediction(accession)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ProteinStructureError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post(
        "/api/v1/research/runs/{run_id}/steps/{step_id}/datasets/geo/{accession}/download"
    )
    async def download_geo_series_matrix(run_id: UUID, step_id: UUID, accession: str):
        """Download the compressed GEO Series Matrix into a private run workspace."""
        try:
            app.state.execution_store.start_step(run_id, step_id)
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except WorkflowConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        try:
            output_dir = app.state.artifact_workspace.outputs_directory(run_id)
            dataset = await app.state.geo_client.download_series_matrix(
                accession,
                destination_root=output_dir,
            )
            local_path = output_dir / dataset.relative_path
            artifact = app.state.artifact_workspace.register_file(
                app.state.execution_store,
                run_id=run_id,
                step_id=step_id,
                kind="dataset",
                path=local_path,
                provenance={
                    "source_url": str(dataset.source_url),
                    "accession": dataset.accession,
                    "sha256": dataset.sha256,
                    "retrieved_at": dataset.retrieved_at.isoformat(),
                    "compressed": dataset.compressed,
                },
            )
            app.state.execution_store.complete_step(
                run_id,
                step_id,
                {
                    "accession": dataset.accession,
                    "artifact_id": str(artifact.artifact_id),
                    "sha256": artifact.sha256,
                    "size_bytes": artifact.size_bytes,
                },
            )
            return {"dataset": dataset, "artifact": artifact}
        except GeoError as exc:
            app.state.execution_store.fail_step(run_id, step_id, str(exc))
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except Exception as exc:
            app.state.execution_store.fail_step(run_id, step_id, str(exc))
            raise HTTPException(status_code=500, detail="GEO download or artifact registration failed") from exc

    @app.post(
        "/api/v1/research/runs/{run_id}/steps/{step_id}/proteins/{accession}/alphafold/download"
    )
    async def download_alphafold_structure(
        run_id: UUID,
        step_id: UUID,
        accession: str,
        format: str = Query(default="cif", pattern="^(cif|pdb)$"),
    ):
        """Download an AlphaFold prediction and store checksum/provenance."""
        try:
            app.state.execution_store.start_step(run_id, step_id)
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except WorkflowConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        try:
            prediction = await app.state.protein_client.get_alphafold_prediction(accession)
            output_dir = app.state.artifact_workspace.outputs_directory(run_id)
            downloaded = await app.state.protein_client.download_prediction(
                prediction,
                format=format,
                destination_root=output_dir,
            )
            local_path = output_dir / downloaded.relative_path
            artifact = app.state.artifact_workspace.register_file(
                app.state.execution_store,
                run_id=run_id,
                step_id=step_id,
                kind="protein_structure",
                path=local_path,
                provenance={
                    "source_url": str(downloaded.source_url),
                    "uniprot_accession": downloaded.accession,
                    "model_id": downloaded.model_id,
                    "sha256": downloaded.sha256,
                    "prediction_is_experimental": False,
                },
            )
            app.state.execution_store.complete_step(
                run_id,
                step_id,
                {
                    "accession": downloaded.accession,
                    "model_id": downloaded.model_id,
                    "artifact_id": str(artifact.artifact_id),
                    "sha256": artifact.sha256,
                },
            )
            return {"prediction": prediction, "download": downloaded, "artifact": artifact}
        except ValueError as exc:
            app.state.execution_store.fail_step(run_id, step_id, str(exc))
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ProteinStructureError as exc:
            app.state.execution_store.fail_step(run_id, step_id, str(exc))
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except Exception as exc:
            app.state.execution_store.fail_step(run_id, step_id, str(exc))
            raise HTTPException(
                status_code=500,
                detail="AlphaFold download or artifact registration failed",
            ) from exc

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
