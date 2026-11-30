"""FastAPI application for research planning and the local evidence ledger."""

import asyncio
import ipaddress
import json
import os
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict
from starlette.concurrency import run_in_threadpool

from openresearch.agents.conversation import ResearchConversationAgent
from openresearch.agents.research_planner import ResearchPlanner
from openresearch.contracts.analysis import PathwayEnrichmentRequest
from openresearch.contracts.datasets import GeoSeriesMatrixInspection
from openresearch.contracts.evidence import (
    EvidenceClassificationAmendmentRequest,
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
from openresearch.contracts.execution import (
    ApprovalRequest,
    ConversationCreate,
    ConversationMessageInput,
    ResearchRunInput,
    ResearchRunRecord,
    SpeechRequest,
)
from openresearch.contracts.identity import WorkspacePermission
from openresearch.contracts.literature import PubMedAbstract, PubMedSearchResponse
from openresearch.contracts.model import ModelDataPolicy
from openresearch.contracts.research import ResearchPlan, ResearchRequest
from openresearch.datasets.geo import GeoClient, GeoError
from openresearch.datasets.inspect import GeoInspectionError, inspect_geo_series_matrix
from openresearch.literature.pubmed import PubMedClient, PubMedError
from openresearch.llm.gateway import HybridModelGateway, ModelRequestContext
from openresearch.llm.openai_compatible import ModelConfigurationError, ModelGatewayError
from openresearch.omics.deseq2 import OmicsDependencyError, OmicsInputError, run_deseq2
from openresearch.omics.pathways import (
    PathwayAnalysisError,
    PathwayDependencyError,
    run_enrichr,
)
from openresearch.plugins.bootstrap import install_builtin_plugins
from openresearch.plugins.security import (
    require_active_workspace,
    require_authenticated_principal,
    require_project_permission,
    require_run_project_permission,
)
from openresearch.reports.generator import build_research_report
from openresearch.security.authorization import AuthorizationError, require_workspace_permission
from openresearch.security.keycloak import (
    KeycloakConfigurationError,
    KeycloakOIDCVerifier,
)
from openresearch.storage.artifacts import ArtifactStorageError, ArtifactWorkspace
from openresearch.storage.evidence import (
    DuplicateSourceError,
    EvidenceConflictError,
    EvidenceNotFoundError,
    ResearchCaseNotFoundError,
    SourceNotFoundError,
    SQLiteEvidenceStore,
)
from openresearch.storage.execution import (
    SQLiteExecutionStore,
    WorkflowConflictError,
    WorkflowNotFoundError,
)
from openresearch.storage.identity import SQLiteIdentityStore
from openresearch.structure.protein import ProteinStructureClient, ProteinStructureError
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
    execution_workflows_available: bool
    execution_requires_human_approval: bool
    scientific_execution_enabled: bool


def _build_conversation_context(
    evidence_store: SQLiteEvidenceStore,
    execution_store: SQLiteExecutionStore,
    research_id: UUID | None,
) -> str | None:
    """Build a bounded, read-only snapshot for the conversation model."""
    if research_id is None:
        return None
    case = next(
        (item for item in evidence_store.list_cases(limit=200) if item.research_id == research_id),
        None,
    )
    if case is None:
        return None

    evidence_header = (
        "Saved evidence records (claim paraphrases; not independently verified facts):"
    )
    constraints_summary = ", ".join(case.constraints) or "none supplied"
    context_lines = [
        "Current research case (persisted application state):",
        f"Research question: {case.question}",
        f"Discipline: {case.discipline or 'not specified'}",
        f"Context: {case.context or 'not supplied'}",
        f"Constraints: {constraints_summary}",
        "",
        evidence_header,
    ]
    evidence_records = evidence_store.list_evidence(research_id=case.research_id, limit=15)
    source_records = evidence_store.list_sources(limit=500)
    sources_by_id = {source.source_id: source for source in source_records}
    if not evidence_records:
        context_lines.append("No claim-level evidence records are saved.")
    for evidence in evidence_records:
        source = sources_by_id.get(evidence.source_id)
        source_title = source.title if source else str(evidence.source_id)
        source_identifier = (
            source.doi or source.pmid or str(source.url) if source else str(evidence.source_id)
        )
        context_lines.extend(
            [
                (
                    f"- Claim: {evidence.claim_text[:900]} "
                    f"[{evidence.claim_type}; {evidence.direction}; "
                    f"review={evidence.review_status}]"
                ),
                (
                    f"  Source: {source_title}; identifier={source_identifier}; "
                    f"locator={evidence.source_locator}"
                ),
                (
                    f"  Study design: {evidence.study_design}; "
                    f"assessment={evidence.assessment_level}; "
                    f"limitations={'; '.join(evidence.limitations[:5])}"
                ),
            ]
        )
    context_lines.extend(["", "Recent execution runs and artifacts:"])
    recent_runs = execution_store.list_runs(research_id=case.research_id, limit=5)
    if not recent_runs:
        context_lines.append("No research runs have been saved.")
    for research_run in recent_runs:
        context_lines.append(
            f"- Run {research_run.run_id}: {research_run.title}; status={research_run.status}"
        )
        for step in research_run.steps[:10]:
            step_operation = step.execution_operation or "planning-only"
            context_lines.append(
                f"  - {step.title}; operation={step_operation}; "
                f"status={step.status}; approval={step.approval_status}"
            )
            if step.output_manifest:
                context_lines.append(
                    "    Recorded output manifest: " + str(step.output_manifest)[:1_000]
                )
        for artifact in execution_store.list_artifacts(research_run.run_id)[-5:]:
            context_lines.append(
                f"  - Artifact: {artifact.name}; kind={artifact.kind}; "
                f"sha256={artifact.sha256}; bytes={artifact.size_bytes}"
            )
    context_lines.extend(
        [
            "",
            "Interpretation rule: evidence review status is a curation state, not a scientific "
            "truth label. Run completion is technical status, not proof of scientific validity.",
        ]
    )
    return "\n".join(context_lines)[:16_000]


def _model_context_for_case(
    evidence_store: SQLiteEvidenceStore,
    research_id: UUID | None,
) -> ModelRequestContext:
    """Derive model routing policy from persisted case state, never from request fields."""
    if research_id is None:
        return ModelRequestContext(data_policy=ModelDataPolicy.LOCAL_ONLY)
    case = next(
        (item for item in evidence_store.list_cases(limit=200) if item.research_id == research_id),
        None,
    )
    if case is None:
        return ModelRequestContext(data_policy=ModelDataPolicy.LOCAL_ONLY)
    return ModelRequestContext(
        data_policy=case.model_data_policy,
        approved_cloud_providers=frozenset(case.approved_cloud_providers),
        project_id=str(case.research_id),
    )


def create_app(
    planner: ResearchPlanner | None = None,
    *,
    evidence_store: SQLiteEvidenceStore | None = None,
    pubmed_client: PubMedClient | None = None,
    execution_store: SQLiteExecutionStore | None = None,
    conversation_agent: ResearchConversationAgent | None = None,
    model_gateway: HybridModelGateway | None = None,
    voice_service: OpenAICompatibleVoice | None = None,
    geo_client: GeoClient | None = None,
    protein_client: ProteinStructureClient | None = None,
    artifact_workspace: ArtifactWorkspace | None = None,
    database_path: str | Path | None = None,
    load_from_environment: bool = True,
) -> FastAPI:
    """Create an application with injectable model and persistence dependencies."""
    configured_planner = planner
    configured_model = model_gateway
    if configured_model is None and load_from_environment:
        try:
            configured_model = HybridModelGateway.from_env()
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
    app.state.model_gateway = configured_model
    app.state.conversation_agent = configured_conversation_agent
    app.state.evidence_store = configured_store
    app.state.execution_store = configured_execution_store
    app.state.pubmed_client = pubmed_client or PubMedClient.from_env()
    app.state.voice_service = configured_voice
    app.state.geo_client = configured_geo
    app.state.protein_client = configured_protein_client
    app.state.artifact_workspace = configured_workspace
    identity_store = SQLiteIdentityStore(configured_path)
    app.state.identity_store = identity_store
    app.state.project_workspace_resolver = identity_store.resolve_project_workspace
    app.state.dev_identity_enabled = (
        load_from_environment
        and os.getenv("OPENRESEARCH_DEV_IDENTITY_ENABLED", "").strip().lower() == "true"
    )
    app.state.dev_identity_name = os.getenv(
        "OPENRESEARCH_DEV_IDENTITY_NAME", "Local development"
    ).strip() or "Local development"

    @app.middleware("http")
    async def restrict_development_server_to_loopback(request: Request, call_next):
        """Keep every API surface local while the shared development identity is enabled."""
        if app.state.dev_identity_enabled:
            client_host = request.client.host if request.client else ""
            try:
                is_loopback = ipaddress.ip_address(client_host).is_loopback
            except ValueError:
                is_loopback = False
            if not is_loopback:
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Local development mode accepts loopback clients only."},
                )
        return await call_next(request)

    @app.middleware("http")
    async def authenticate_api_requests(request: Request, call_next):
        """Require an established principal for every API route except public health."""
        if request.url.path.startswith("/api/"):
            try:
                require_authenticated_principal(request)
            except HTTPException as exc:
                return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
        return await call_next(request)
    try:
        app.state.keycloak_verifier = (
            KeycloakOIDCVerifier.from_env() if load_from_environment else None
        )
    except KeycloakConfigurationError as exc:
        raise RuntimeError(f"Invalid Keycloak configuration: {exc}") from exc

    install_builtin_plugins(app)

    @app.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        """Report API status and whether planning and evidence persistence are available."""
        return HealthResponse(
            status="ok",
            llm_configured=app.state.planner is not None,
            evidence_ledger_enabled=True,
            pubmed_search_enabled=True,
            voice_configured=app.state.voice_service is not None,
            execution_workflows_available=True,
            execution_requires_human_approval=True,
            scientific_execution_enabled=False,
        )

    @app.post("/api/v1/research/plans", response_model=ResearchPlan)
    async def create_research_plan(
        request: ResearchRequest,
        research_id: Annotated[UUID | None, Query()] = None,
    ) -> ResearchPlan:
        """Generate a plan using policy persisted on its research case."""
        active_planner: ResearchPlanner | None = app.state.planner
        if active_planner is None:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Research planning is not configured. Set "
                    "OPENRESEARCH_LLM_BASE_URL and OPENRESEARCH_LLM_MODEL."
                ),
            )
        if research_id is not None and not any(
            item.research_id == research_id
            for item in app.state.evidence_store.list_cases(limit=200)
        ):
            raise HTTPException(status_code=404, detail="Research case does not exist")
        model_context = _model_context_for_case(app.state.evidence_store, research_id)
        try:
            return await active_planner.create_plan(request, model_context=model_context)
        except ModelGatewayError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post(
        "/api/v1/research/runs",
        status_code=201,
        response_model=ResearchRunRecord,
    )
    def create_research_run(request: ResearchRunInput, http_request: Request):
        """Save a proposed plan as an auditable run inside its owning workspace."""
        cases = app.state.evidence_store.list_cases(limit=200)
        case = next(
            (item for item in cases if item.research_id == request.research_id),
            None,
        )
        if case is None:
            raise HTTPException(status_code=404, detail="Research case does not exist")
        workspace_id = app.state.project_workspace_resolver(request.research_id)
        principal = require_authenticated_principal(http_request)
        if workspace_id is None:
            raise HTTPException(status_code=404, detail="Research project is not available.")
        try:
            require_workspace_permission(
                principal, workspace_id, WorkspacePermission.CREATE_RESEARCH_RUN
            )
        except AuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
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
        http_request: Request,
        research_id: UUID | None = None,
        limit: int = Query(default=100, ge=1, le=200),
    ):
        workspace_id = require_active_workspace(http_request)
        runs = app.state.execution_store.list_runs(research_id=research_id, limit=limit)
        return [
            run
            for run in runs
            if app.state.project_workspace_resolver(run.research_id) == workspace_id
        ]

    @app.get("/api/v1/research/runs/{run_id}")
    def get_research_run(run_id: UUID, http_request: Request):
        require_run_project_permission(http_request, run_id, WorkspacePermission.READ_PROJECT)
        try:
            return app.state.execution_store.get_run(run_id)
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/research/runs/{run_id}/steps/{step_id}/approval")
    def decide_step_approval(
        run_id: UUID,
        step_id: UUID,
        request: ApprovalRequest,
        http_request: Request,
    ):
        require_run_project_permission(http_request, run_id, WorkspacePermission.DECIDE_APPROVAL)
        try:
            return app.state.execution_store.decide_approval(run_id, step_id, request)
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except WorkflowConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/v1/research/runs/{run_id}/events")
    def list_run_events(run_id: UUID, http_request: Request):
        require_run_project_permission(http_request, run_id, WorkspacePermission.READ_PROJECT)
        try:
            return app.state.execution_store.list_events(run_id)
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/v1/research/runs/{run_id}/artifacts")
    def list_run_artifacts(run_id: UUID, http_request: Request):
        require_run_project_permission(http_request, run_id, WorkspacePermission.READ_ARTIFACT)
        try:
            return app.state.execution_store.list_artifacts(run_id)
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post(
        "/api/v1/conversations",
        status_code=201,
    )
    def create_conversation(request: ConversationCreate, http_request: Request):
        if request.research_id is None:
            raise HTTPException(
                status_code=422,
                detail="Conversations must be attached to an explicit research project.",
            )
        require_project_permission(
            http_request, request.research_id, WorkspacePermission.EDIT_PROJECT
        )
        return app.state.execution_store.create_conversation(request)

    @app.get("/api/v1/conversations")
    def list_conversations(
        http_request: Request,
        limit: int = Query(default=100, ge=1, le=200),
    ):
        workspace_id = require_active_workspace(http_request)
        return [
            item
            for item in app.state.execution_store.list_conversations(limit=limit)
            if item.research_id is not None
            and app.state.project_workspace_resolver(item.research_id) == workspace_id
        ]

    @app.get("/api/v1/conversations/{conversation_id}/messages")
    def list_conversation_messages(
        conversation_id: UUID,
        http_request: Request,
        limit: int = Query(default=100, ge=1, le=200),
    ):
        try:
            conversation = app.state.execution_store.get_conversation(conversation_id)
            if conversation.research_id is None:
                raise HTTPException(status_code=404, detail="Conversation project is unavailable.")
            require_project_permission(
                http_request, conversation.research_id, WorkspacePermission.READ_PROJECT
            )
            return app.state.execution_store.list_messages(conversation_id, limit=limit)
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/conversations/{conversation_id}/messages")
    async def send_conversation_message(
        conversation_id: UUID,
        request: ConversationMessageInput,
        http_request: Request,
    ):
        if app.state.conversation_agent is None:
            raise HTTPException(
                status_code=503,
                detail="Conversation model is not configured.",
            )
        try:
            conversation = app.state.execution_store.get_conversation(conversation_id)
            if conversation.research_id is None:
                raise HTTPException(status_code=404, detail="Conversation project is unavailable.")
            require_project_permission(
                http_request, conversation.research_id, WorkspacePermission.EDIT_PROJECT
            )
            app.state.execution_store.add_message(
                conversation_id,
                "user",
                request.content,
                request.modality,
            )
            context = _build_conversation_context(
                app.state.evidence_store,
                app.state.execution_store,
                conversation.research_id,
            )
            messages = app.state.execution_store.list_chat_messages_for_model(
                conversation_id, limit=20
            )
            reply_kwargs = {"research_context": context}
            if app.state.model_gateway is not None:
                reply_kwargs["model_context"] = _model_context_for_case(
                    app.state.evidence_store,
                    conversation.research_id,
                )
            reply = await app.state.conversation_agent.reply(messages, **reply_kwargs)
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

    @app.post("/api/v1/conversations/{conversation_id}/messages/stream")
    async def stream_conversation_message(
        conversation_id: UUID,
        request: ConversationMessageInput,
        http_request: Request,
    ):
        """Stream assistant deltas as Server-Sent Events and persist only complete replies."""
        if app.state.conversation_agent is None:
            raise HTTPException(status_code=503, detail="Conversation model is not configured.")
        if not hasattr(app.state.conversation_agent, "reply_stream"):
            raise HTTPException(
                status_code=501,
                detail="The configured conversation agent does not support streaming.",
            )
        try:
            conversation = app.state.execution_store.get_conversation(conversation_id)
            if conversation.research_id is None:
                raise HTTPException(status_code=404, detail="Conversation project is unavailable.")
            require_project_permission(
                http_request, conversation.research_id, WorkspacePermission.EDIT_PROJECT
            )
            app.state.execution_store.add_message(
                conversation_id,
                "user",
                request.content,
                request.modality,
            )
            context = _build_conversation_context(
                app.state.evidence_store,
                app.state.execution_store,
                conversation.research_id,
            )
            messages = app.state.execution_store.list_chat_messages_for_model(
                conversation_id, limit=20
            )
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        async def event_stream():
            chunks: list[str] = []
            try:
                stream_kwargs = {"research_context": context}
                if app.state.model_gateway is not None:
                    stream_kwargs["model_context"] = _model_context_for_case(
                        app.state.evidence_store,
                        conversation.research_id,
                    )
                async for chunk in app.state.conversation_agent.reply_stream(
                    messages,
                    **stream_kwargs,
                ):
                    if chunk:
                        chunks.append(chunk)
                        yield "data: " + json.dumps({"token": chunk}, ensure_ascii=False) + "\n\n"
                reply = "".join(chunks).strip()
                if not reply:
                    error_data = json.dumps({"detail": "The model returned an empty response."})
                    yield f"event: error\ndata: {error_data}\n\n"
                    return
                app.state.execution_store.add_message(conversation_id, "assistant", reply, "text")
                yield 'event: done\ndata: {"saved":true}\n\n'
            except asyncio.CancelledError:
                # A disconnected client cancels the generator and closes the provider stream.
                raise
            except (ModelGatewayError, RuntimeError) as exc:
                detail = str(exc).replace("\n", " ")[:500]
                yield "event: error\ndata: " + json.dumps({"detail": detail}) + "\n\n"

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/v1/voice/transcriptions")
    async def transcribe_voice(request: Request):
        if app.state.voice_service is None:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Voice input is not configured. Set OPENRESEARCH_AUDIO_BASE_URL "
                    "and OPENRESEARCH_STT_MODEL."
                ),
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

    @app.post("/api/v1/research/runs/{run_id}/steps/{step_id}/datasets/geo/{accession}/download")
    async def download_geo_series_matrix(
        run_id: UUID, step_id: UUID, accession: str, http_request: Request
    ):
        """Download the compressed GEO Series Matrix into an authorized run workspace."""
        require_run_project_permission(
            http_request, run_id, WorkspacePermission.EXECUTE_RESEARCH_RUN
        )
        try:
            app.state.execution_store.start_step(
                run_id,
                step_id,
                expected_operation="geo_series_matrix_download",
            )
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
            raise HTTPException(
                status_code=500,
                detail="GEO download or artifact registration failed",
            ) from exc

    @app.post(
        "/api/v1/research/runs/{run_id}/steps/{step_id}/proteins/{accession}/alphafold/download"
    )
    async def download_alphafold_structure(
        run_id: UUID,
        step_id: UUID,
        accession: str,
        http_request: Request,
        format: str = Query(default="cif", pattern="^(cif|pdb)$"),
    ):
        """Download an AlphaFold prediction and store checksum/provenance."""
        require_run_project_permission(
            http_request, run_id, WorkspacePermission.EXECUTE_RESEARCH_RUN
        )
        try:
            app.state.execution_store.start_step(
                run_id,
                step_id,
                expected_operation="alphafold_structure_download",
            )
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

    @app.post("/api/v1/research/runs/{run_id}/steps/{step_id}/analysis/differential-expression")
    async def execute_differential_expression(
        run_id: UUID,
        step_id: UUID,
        http_request: Request,
        counts_file: Annotated[UploadFile, File()],
        metadata_file: Annotated[UploadFile, File()],
        condition_column: Annotated[str, Form()],
        tested_level: Annotated[str, Form()],
        reference_level: Annotated[str, Form()],
        alpha: Annotated[float, Form()] = 0.05,
        n_cpus: Annotated[int, Form()] = 2,
    ):
        """Run PyDESeq2 from user-supplied raw integer counts and sample metadata."""
        require_run_project_permission(
            http_request, run_id, WorkspacePermission.EXECUTE_RESEARCH_RUN
        )
        try:
            app.state.execution_store.start_step(
                run_id,
                step_id,
                expected_operation="differential_expression",
            )
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except WorkflowConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        try:
            counts_bytes = await counts_file.read(100 * 1024 * 1024 + 1)
            metadata_bytes = await metadata_file.read(20 * 1024 * 1024 + 1)
            counts_path, counts_sha, counts_size = app.state.artifact_workspace.save_upload(
                run_id,
                counts_file.filename or "counts.tsv",
                counts_bytes,
                max_bytes=100 * 1024 * 1024,
                step_id=step_id,
            )
            metadata_path, metadata_sha, metadata_size = app.state.artifact_workspace.save_upload(
                run_id,
                metadata_file.filename or "sample_metadata.tsv",
                metadata_bytes,
                max_bytes=20 * 1024 * 1024,
                step_id=step_id,
            )
            counts_artifact = app.state.artifact_workspace.register_file(
                app.state.execution_store,
                run_id=run_id,
                step_id=step_id,
                kind="expression_matrix",
                path=counts_path,
                provenance={"sha256": counts_sha, "uploaded_size_bytes": counts_size},
            )
            metadata_artifact = app.state.artifact_workspace.register_file(
                app.state.execution_store,
                run_id=run_id,
                step_id=step_id,
                kind="other",
                path=metadata_path,
                provenance={"sha256": metadata_sha, "uploaded_size_bytes": metadata_size},
            )
            output_dir = app.state.artifact_workspace.step_outputs_directory(run_id, step_id)
            result = await run_in_threadpool(
                run_deseq2,
                counts_path,
                metadata_path,
                condition_column=condition_column,
                tested_level=tested_level,
                reference_level=reference_level,
                output_dir=output_dir,
                alpha=alpha,
                n_cpus=n_cpus,
            )
            result_artifact = app.state.artifact_workspace.register_file(
                app.state.execution_store,
                run_id=run_id,
                step_id=step_id,
                kind="differential_expression",
                path=result["results_path"],
                provenance={
                    "method": result["method"],
                    "condition_column": condition_column,
                    "tested_level": tested_level,
                    "reference_level": reference_level,
                    "alpha": alpha,
                    "input_counts_sha256": counts_artifact.sha256,
                    "metadata_sha256": metadata_artifact.sha256,
                    "design_formula": result["design_formula"],
                },
            )
            figure_artifact = None
            if result.get("volcano_plot_path"):
                figure_artifact = app.state.artifact_workspace.register_file(
                    app.state.execution_store,
                    run_id=run_id,
                    step_id=step_id,
                    kind="figure",
                    path=result["volcano_plot_path"],
                    provenance={"method": result["method"], "figure_type": "volcano_plot"},
                )
            app.state.execution_store.complete_step(
                run_id,
                step_id,
                {
                    "method": result["method"],
                    "sample_count": result["sample_count"],
                    "gene_count_tested": result["gene_count_tested"],
                    "significant_gene_count": result["significant_gene_count"],
                    "alpha": alpha,
                    "counts_artifact_id": str(counts_artifact.artifact_id),
                    "metadata_artifact_id": str(metadata_artifact.artifact_id),
                    "results_artifact_id": str(result_artifact.artifact_id),
                    "figure_artifact_id": (
                        str(figure_artifact.artifact_id) if figure_artifact else None
                    ),
                    "limitations": result["limitations"],
                },
            )
            return {
                "analysis": result,
                "artifacts": {
                    "counts": counts_artifact,
                    "metadata": metadata_artifact,
                    "results": result_artifact,
                    "figure": figure_artifact,
                },
            }
        except OmicsDependencyError as exc:
            app.state.execution_store.fail_step(run_id, step_id, str(exc))
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except OmicsInputError as exc:
            app.state.execution_store.fail_step(run_id, step_id, str(exc))
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ValueError as exc:
            app.state.execution_store.fail_step(run_id, step_id, str(exc))
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            app.state.execution_store.fail_step(run_id, step_id, str(exc))
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        except Exception as exc:
            app.state.execution_store.fail_step(run_id, step_id, str(exc))
            raise HTTPException(
                status_code=500,
                detail="Differential expression or artifact registration failed",
            ) from exc

    @app.post("/api/v1/research/runs/{run_id}/steps/{step_id}/analysis/pathways")
    async def execute_pathway_enrichment(
        run_id: UUID,
        step_id: UUID,
        request: PathwayEnrichmentRequest,
        http_request: Request,
    ):
        """Run Enrichr only after explicit approval to transmit the gene list externally."""
        if not request.external_service_approved:
            raise HTTPException(
                status_code=403,
                detail="Explicit approval is required before sending gene identifiers to Enrichr.",
            )
        require_run_project_permission(
            http_request, run_id, WorkspacePermission.EXECUTE_RESEARCH_RUN
        )
        try:
            app.state.execution_store.start_step(
                run_id,
                step_id,
                expected_operation="pathway_enrichment",
            )
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except WorkflowConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        try:
            output_dir = app.state.artifact_workspace.step_outputs_directory(run_id, step_id)
            genes_path, genes_sha, _ = app.state.artifact_workspace.save_upload(
                run_id,
                "approved_gene_list.txt",
                ("\n".join(request.genes) + "\n").encode("utf-8"),
                max_bytes=1_000_000,
                preferred_name="approved_gene_list.txt",
                step_id=step_id,
            )
            gene_list_artifact = app.state.artifact_workspace.register_file(
                app.state.execution_store,
                run_id=run_id,
                step_id=step_id,
                kind="other",
                path=genes_path,
                provenance={
                    "sha256": genes_sha,
                    "external_service": "Enrichr",
                    "user_approved_external_transfer": True,
                },
            )
            result = await run_in_threadpool(
                run_enrichr,
                request.genes,
                gene_set_library=request.gene_set_library,
                output_dir=output_dir,
                external_service_approved=request.external_service_approved,
                background_genes=request.background_genes,
                cutoff=request.cutoff,
            )
            result_artifact = app.state.artifact_workspace.register_file(
                app.state.execution_store,
                run_id=run_id,
                step_id=step_id,
                kind="pathway_enrichment",
                path=result["results_path"],
                provenance={
                    "method": result["method"],
                    "gene_set_library": request.gene_set_library,
                    "gene_list_sha256": gene_list_artifact.sha256,
                    "external_service": "Enrichr",
                    "cutoff": request.cutoff,
                },
            )
            app.state.execution_store.complete_step(
                run_id,
                step_id,
                {
                    "gene_set_library": request.gene_set_library,
                    "input_gene_count": result["input_gene_count"],
                    "enriched_term_count": result["enriched_term_count"],
                    "result_artifact_id": str(result_artifact.artifact_id),
                    "external_service_used": True,
                    "limitations": result["limitations"],
                },
            )
            return {
                "analysis": result,
                "gene_list_artifact": gene_list_artifact,
                "result_artifact": result_artifact,
            }
        except PathwayDependencyError as exc:
            app.state.execution_store.fail_step(run_id, step_id, str(exc))
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except (PathwayAnalysisError, PermissionError, ValueError) as exc:
            app.state.execution_store.fail_step(run_id, step_id, str(exc))
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            app.state.execution_store.fail_step(run_id, step_id, str(exc))
            raise HTTPException(status_code=502, detail="Pathway enrichment failed") from exc

    @app.post(
        "/api/v1/research/runs/{run_id}/artifacts/{artifact_id}/inspect-geo-series-matrix",
    )
    async def inspect_geo_artifact(
        run_id: UUID, artifact_id: UUID, http_request: Request
    ) -> GeoSeriesMatrixInspection:
        """Inspect a downloaded GEO Series Matrix and preserve a JSON report artifact."""
        require_run_project_permission(http_request, run_id, WorkspacePermission.READ_ARTIFACT)
        try:
            run = app.state.execution_store.get_run(run_id)
            artifact = app.state.execution_store.get_artifact(run_id, artifact_id)
            if artifact.kind != "dataset":
                raise HTTPException(
                    status_code=409,
                    detail="Only dataset artifacts can be inspected as GEO Series Matrix.",
                )
            if artifact.step_id is None:
                raise HTTPException(
                    status_code=409,
                    detail="Dataset artifact is not associated with a completed research step.",
                )
            step = next(
                (item for item in run.steps if item.step_id == artifact.step_id),
                None,
            )
            if step is None or step.status != "completed":
                raise HTTPException(
                    status_code=409,
                    detail="The dataset download step must be completed before inspection.",
                )
            accession = artifact.provenance.get("accession")
            if not accession:
                raise HTTPException(
                    status_code=422,
                    detail="Dataset artifact is missing its GEO accession provenance.",
                )
            dataset_path = app.state.artifact_workspace.resolve_artifact(artifact.relative_path)
            report = await run_in_threadpool(
                inspect_geo_series_matrix,
                dataset_path,
                accession=accession,
            )
            report_dir = app.state.artifact_workspace.step_outputs_directory(
                run_id,
                artifact.step_id,
            )
            report_path = report_dir / "geo_series_matrix_inspection.json"
            report_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
            inspection_artifact = app.state.artifact_workspace.register_file(
                app.state.execution_store,
                run_id=run_id,
                step_id=artifact.step_id,
                kind="other",
                path=report_path,
                provenance={
                    "inspection_of_artifact_id": str(artifact.artifact_id),
                    "source_accession": accession,
                    "inspection_type": "geo_series_matrix_structure",
                },
            )
            app.state.execution_store.record_event(
                run_id,
                "geo_series_matrix_inspected",
                step_id=artifact.step_id,
                detail={
                    "source_artifact_id": str(artifact.artifact_id),
                    "inspection_artifact_id": str(inspection_artifact.artifact_id),
                    "sample_count": report.sample_count,
                    "gene_rows": report.gene_rows,
                    "may_be_integer_like": report.may_be_integer_like,
                },
            )
            return {
                "inspection": report,
                "inspection_artifact": inspection_artifact,
            }
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ArtifactStorageError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except GeoInspectionError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/v1/research/runs/{run_id}/report")
    def generate_run_report(run_id: UUID, http_request: Request):
        """Generate a traceable Markdown report from stored run, evidence, events, and artifacts."""
        require_run_project_permission(http_request, run_id, WorkspacePermission.EDIT_PROJECT)
        try:
            run = app.state.execution_store.get_run(run_id)
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        evidence = app.state.evidence_store.list_evidence(
            research_id=run.research_id,
            limit=200,
        )
        sources = app.state.evidence_store.list_sources(limit=500)
        events = app.state.execution_store.list_events(run_id)
        artifacts_before_report = app.state.execution_store.list_artifacts(run_id)
        markdown = build_research_report(
            run,
            evidence=evidence,
            sources=sources,
            events=events,
            artifacts=artifacts_before_report,
        )
        output_dir = app.state.artifact_workspace.outputs_directory(run_id)
        report_path = output_dir / "research_report.md"
        report_path.write_text(markdown, encoding="utf-8")
        artifact = app.state.artifact_workspace.register_file(
            app.state.execution_store,
            run_id=run_id,
            step_id=None,
            kind="report",
            path=report_path,
            provenance={
                "generator": "OpenResearch AI template report generator",
                "included_evidence_count": len(evidence),
                "included_source_count": len(sources),
                "included_event_count": len(events),
                "run_status_at_generation": run.status,
            },
        )
        app.state.execution_store.record_event(
            run_id,
            "report_generated",
            detail={
                "artifact_id": str(artifact.artifact_id),
                "sha256": artifact.sha256,
                "evidence_count": len(evidence),
                "artifact_count": len(artifacts_before_report),
            },
        )
        return {
            "report": markdown,
            "artifact": artifact,
            "included_evidence_count": len(evidence),
            "included_artifact_count": len(artifacts_before_report),
        }

    @app.get("/api/v1/research/runs/{run_id}/artifacts/{artifact_id}/download")
    def download_run_artifact(run_id: UUID, artifact_id: UUID, http_request: Request):
        """Download an artifact only after checking its run ownership and workspace path."""
        require_run_project_permission(http_request, run_id, WorkspacePermission.READ_ARTIFACT)
        try:
            artifact = app.state.execution_store.get_artifact(run_id, artifact_id)
            path = app.state.artifact_workspace.resolve_artifact(artifact.relative_path)
        except WorkflowNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ArtifactStorageError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return FileResponse(
            path,
            media_type=artifact.media_type,
            filename=artifact.name,
        )

    @app.post(
        "/api/v1/research/cases",
        response_model=ResearchCaseRecord,
        status_code=201,
    )
    def create_research_case(
        payload: ResearchCaseInput,
        http_request: Request,
    ) -> ResearchCaseRecord:
        """Create a research case inside the caller's authenticated active workspace."""
        principal = require_authenticated_principal(http_request)
        workspace_id = require_active_workspace(http_request)
        try:
            require_workspace_permission(
                principal, workspace_id, WorkspacePermission.CREATE_PROJECT
            )
        except AuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        case = app.state.evidence_store.create_case(payload)
        app.state.identity_store.assign_project_workspace(
            case.research_id, workspace_id, principal.user_id
        )
        gateway: HybridModelGateway | None = app.state.model_gateway
        if gateway is None:
            return case
        default_context = gateway.default_context
        if (
            default_context.data_policy != ModelDataPolicy.LOCAL_ONLY
            or default_context.approved_cloud_providers
        ):
            case = app.state.evidence_store.set_case_model_policy(
                case.research_id,
                default_context.data_policy,
                approved_cloud_providers=sorted(default_context.approved_cloud_providers),
            )
        return case

    @app.get(
        "/api/v1/research/cases",
        response_model=list[ResearchCaseRecord],
    )
    def list_research_cases(
        http_request: Request,
        limit: int = Query(default=100, ge=1, le=200),
    ) -> list[ResearchCaseRecord]:
        """List only research cases mapped to the caller's active workspace."""
        workspace_id = require_active_workspace(http_request)
        return [
            item
            for item in app.state.evidence_store.list_cases(limit=limit)
            if app.state.project_workspace_resolver(item.research_id) == workspace_id
        ]

    @app.post(
        "/api/v1/research/sources",
        response_model=SourceRecord,
        status_code=201,
    )
    def create_source(request: SourceInput, http_request: Request) -> SourceRecord:
        """Register bibliographic metadata for the authenticated local workspace."""
        require_active_workspace(http_request)
        try:
            return app.state.evidence_store.add_source(request)
        except DuplicateSourceError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get(
        "/api/v1/research/sources",
        response_model=list[SourceRecord],
    )
    def list_sources(
        http_request: Request,
        research_id: UUID | None = None,
        limit: int = Query(default=100, ge=1, le=200),
    ) -> list[SourceRecord]:
        """List sources linked to projects visible in the active workspace."""
        if research_id is not None:
            require_project_permission(
                http_request, research_id, WorkspacePermission.READ_PROJECT
            )
            return app.state.evidence_store.list_sources_for_research(
                research_id, limit=limit
            )
        workspace_id = require_active_workspace(http_request)
        cases = [
            item
            for item in app.state.evidence_store.list_cases(limit=200)
            if app.state.project_workspace_resolver(item.research_id) == workspace_id
        ]
        by_id = {}
        for case in cases:
            for source in app.state.evidence_store.list_sources_for_research(
                case.research_id, limit=limit
            ):
                by_id[source.source_id] = source
        return sorted(
            by_id.values(), key=lambda item: item.created_at, reverse=True
        )[:limit]

    @app.post(
        "/api/v1/research/evidence",
        response_model=EvidenceRecord,
        status_code=201,
    )
    def create_evidence(
        request: EvidenceInput, http_request: Request
    ) -> EvidenceRecord:
        """Create a paraphrased evidence claim only inside an authorized project."""
        require_project_permission(
            http_request, request.research_id, WorkspacePermission.EDIT_PROJECT
        )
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
        http_request: Request,
        research_id: UUID | None = None,
        source_id: UUID | None = None,
        review_status: ReviewStatus | None = None,
        limit: int = Query(default=100, ge=1, le=200),
    ) -> list[EvidenceRecord]:
        """List evidence only from projects visible in the active workspace."""
        if research_id is not None:
            require_project_permission(
                http_request, research_id, WorkspacePermission.READ_PROJECT
            )
            return app.state.evidence_store.list_evidence(
                research_id=research_id,
                source_id=source_id,
                review_status=review_status,
                limit=limit,
            )
        workspace_id = require_active_workspace(http_request)
        visible_cases = [
            item
            for item in app.state.evidence_store.list_cases(limit=200)
            if app.state.project_workspace_resolver(item.research_id) == workspace_id
        ]
        records = []
        for case in visible_cases:
            records.extend(
                app.state.evidence_store.list_evidence(
                    research_id=case.research_id,
                    source_id=source_id,
                    review_status=review_status,
                    limit=limit,
                )
            )
        return sorted(records, key=lambda item: item.created_at, reverse=True)[:limit]

    @app.patch(
        "/api/v1/research/evidence/{evidence_id}/classification",
        response_model=EvidenceRecord,
    )
    def amend_evidence_classification(
        evidence_id: UUID,
        request: EvidenceClassificationAmendmentRequest,
        http_request: Request,
    ) -> EvidenceRecord:
        """Correct classification only for evidence in an authorized project."""
        existing = app.state.evidence_store.get_evidence(evidence_id)
        if existing is None:
            raise HTTPException(status_code=404, detail="Evidence record does not exist.")
        require_project_permission(
            http_request, existing.research_id, WorkspacePermission.EDIT_PROJECT
        )
        try:
            return app.state.evidence_store.amend_evidence_classification(
                evidence_id,
                request,
            )
        except EvidenceNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except EvidenceConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get(
        "/api/v1/research/evidence/{evidence_id}/classification-amendments",
    )
    def list_evidence_classification_amendments(
        evidence_id: UUID, http_request: Request
    ):
        """Return amendment history only to members of the owning project."""
        existing = app.state.evidence_store.get_evidence(evidence_id)
        if existing is None:
            raise HTTPException(status_code=404, detail="Evidence record does not exist.")
        require_project_permission(
            http_request, existing.research_id, WorkspacePermission.READ_PROJECT
        )
        return app.state.evidence_store.list_classification_amendments(evidence_id)

    @app.post(
        "/api/v1/research/evidence/{evidence_id}/review",
        response_model=EvidenceRecord,
    )
    def review_evidence(
        evidence_id: UUID,
        request: EvidenceReviewRequest,
        http_request: Request,
    ) -> EvidenceRecord:
        """Record a review decision only inside the owning project."""
        existing = app.state.evidence_store.get_evidence(evidence_id)
        if existing is None:
            raise HTTPException(status_code=404, detail="Evidence record does not exist.")
        require_project_permission(
            http_request, existing.research_id, WorkspacePermission.EDIT_PROJECT
        )
        try:
            return app.state.evidence_store.review_evidence(evidence_id, request)
        except EvidenceNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get(
        "/api/v1/research/evidence/{evidence_id}/reviews",
        response_model=list[EvidenceReviewEvent],
    )
    def list_evidence_reviews(
        evidence_id: UUID, http_request: Request
    ) -> list[EvidenceReviewEvent]:
        """Return review history only to members of the owning project."""
        existing = app.state.evidence_store.get_evidence(evidence_id)
        if existing is None:
            raise HTTPException(status_code=404, detail="Evidence record does not exist.")
        require_project_permission(
            http_request, existing.research_id, WorkspacePermission.READ_PROJECT
        )
        return app.state.evidence_store.list_review_events(evidence_id)

    return app


app = create_app()
