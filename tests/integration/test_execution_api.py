"""Integration tests for research run approvals, conversations, and reports."""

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


def request_api(
    app,
    method: str,
    path: str,
    payload: dict | None = None,
    *,
    content: bytes | None = None,
    headers: dict | None = None,
):
    attach_test_identity(app)

    async def request():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://openresearch.test",
        ) as client:
            return await client.request(
                method,
                path,
                json=payload,
                content=content,
                headers=headers,
            )

    return asyncio.run(request())


class StubConversationAgent:
    def __init__(self):
        self.last_research_context = None

    async def reply(self, messages, *, research_context=None):
        assert messages[-1]["role"] == "user"
        self.last_research_context = research_context
        return "I will distinguish observed evidence from hypotheses."


def test_run_approval_conversation_and_report_lifecycle(tmp_path) -> None:
    conversation_agent = StubConversationAgent()
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "app.sqlite3",
        conversation_agent=conversation_agent,
    )
    case_response = request_api(
        app,
        "POST",
        "/api/v1/research/cases",
        {
            "question": "Investigate evidence for OSMR involvement in schizophrenia.",
            "discipline": "neuroscience",
        },
    )
    assert case_response.status_code == 201
    research_id = case_response.json()["research_id"]

    run_response = request_api(
        app,
        "POST",
        "/api/v1/research/runs",
        {
            "research_id": research_id,
            "title": "OSMR evidence workflow",
            "request": {
                "question": "Investigate evidence for OSMR involvement in schizophrenia.",
                "discipline": "neuroscience",
            },
            "plan": {
                "summary": "A staged evidence assessment.",
                "steps": [
                    {
                        "title": "Retrieve literature",
                        "objective": "Identify relevant publications for screening.",
                        "method": "Run a documented PubMed query and inspect records.",
                        "approval_required": True,
                        "approval_reason": "External service requests require approval.",
                    }
                ],
            },
        },
    )
    assert run_response.status_code == 201
    run = run_response.json()
    assert run["status"] == "awaiting_approval"
    step_id = run["steps"][0]["step_id"]

    approval = request_api(
        app,
        "POST",
        f"/api/v1/research/runs/{run['run_id']}/steps/{step_id}/approval",
        {
            "decision": "approve",
            "rationale": "Limit retrieval to public bibliographic metadata.",
        },
    )
    assert approval.status_code == 200
    assert approval.json()["status"] == "approved"

    source_response = request_api(
        app,
        "POST",
        "/api/v1/research/sources",
        {
            "source_type": "journal_article",
            "title": "A source about a biological pathway",
            "doi": "10.1234/osmr.context.test",
        },
    )
    assert source_response.status_code == 201
    evidence_response = request_api(
        app,
        "POST",
        "/api/v1/research/evidence",
        {
            "research_id": research_id,
            "source_id": source_response.json()["source_id"],
            "claim_text": "The study reports an association in its sampled population.",
            "claim_type": "association",
            "direction": "supports",
            "study_design": "case-control",
            "source_locator": "Abstract; Results",
            "limitations": ["The design does not establish causality."],
        },
    )
    assert evidence_response.status_code == 201

    conversation = request_api(
        app,
        "POST",
        "/api/v1/conversations",
        {"research_id": research_id, "title": "OSMR discussion"},
    )
    assert conversation.status_code == 201
    conversation_id = conversation.json()["conversation_id"]

    reply = request_api(
        app,
        "POST",
        f"/api/v1/conversations/{conversation_id}/messages",
        {"content": "Does association establish causality?", "modality": "voice_transcription"},
    )
    assert reply.status_code == 200
    assert reply.json()["message"]["role"] == "assistant"
    assert "A source about a biological pathway" in conversation_agent.last_research_context
    assert "review=unreviewed" in conversation_agent.last_research_context
    assert "OSMR evidence workflow" in conversation_agent.last_research_context
    assert "sha256=" not in conversation_agent.last_research_context
    history = request_api(
        app,
        "GET",
        f"/api/v1/conversations/{conversation_id}/messages",
    )
    assert [message["role"] for message in history.json()] == ["user", "assistant"]
    assert history.json()[0]["modality"] == "voice_transcription"

    report = request_api(
        app,
        "POST",
        f"/api/v1/research/runs/{run['run_id']}/report",
    )
    assert report.status_code == 200
    assert "Research question" in report.json()["report"]
    assert "Interpretation and limitations" in report.json()["report"]
    assert report.json()["artifact"]["kind"] == "report"

    artifact_id = report.json()["artifact"]["artifact_id"]
    download = request_api(
        app,
        "GET",
        f"/api/v1/research/runs/{run['run_id']}/artifacts/{artifact_id}/download",
    )
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("text/markdown")


def test_conversation_endpoint_rejects_unconfigured_model(tmp_path) -> None:
    app = create_app(load_from_environment=False, database_path=tmp_path / "app.sqlite3")
    case = request_api(
        app,
        "POST",
        "/api/v1/research/cases",
        {"question": "Investigate a test question with sufficient context."},
    )
    conversation = request_api(
        app,
        "POST",
        "/api/v1/conversations",
        {"research_id": case.json()["research_id"], "title": "Unconfigured chat"},
    )
    conversation_id = conversation.json()["conversation_id"]
    response = request_api(
        app,
        "POST",
        f"/api/v1/conversations/{conversation_id}/messages",
        {"content": "Hello"},
    )
    assert response.status_code == 503


def test_pathway_endpoint_requires_external_data_transfer_approval(tmp_path) -> None:
    app = create_app(load_from_environment=False, database_path=tmp_path / "app.sqlite3")
    # A nonexistent run is irrelevant: the service must reject missing transfer approval first.
    from uuid import uuid4

    response = request_api(
        app,
        "POST",
        f"/api/v1/research/runs/{uuid4()}/steps/{uuid4()}/analysis/pathways",
        {
            "genes": ["OSMR", "JAK1"],
            "gene_set_library": "GO_Biological_Process_2023",
            "external_service_approved": False,
        },
    )
    assert response.status_code == 403


def test_approval_cannot_be_reused_for_a_different_execution_endpoint(tmp_path) -> None:
    app = create_app(load_from_environment=False, database_path=tmp_path / "app.sqlite3")
    case_response = request_api(
        app,
        "POST",
        "/api/v1/research/cases",
        {
            "question": "Investigate evidence for OSMR involvement in schizophrenia.",
            "discipline": "neuroscience",
        },
    )
    research_id = case_response.json()["research_id"]
    run_response = request_api(
        app,
        "POST",
        "/api/v1/research/runs",
        {
            "research_id": research_id,
            "title": "Approved differential-expression operation",
            "request": {
                "question": "Investigate evidence for OSMR involvement in schizophrenia.",
                "discipline": "neuroscience",
            },
            "plan": {
                "summary": "One typed and approval-gated scientific operation.",
                "steps": [
                    {
                        "title": "Run differential expression",
                        "objective": "Compare the pre-specified biological conditions.",
                        "method": "Run PyDESeq2 on validated raw integer read counts.",
                        "approval_required": True,
                        "approval_reason": "Review the analysis inputs and compute request.",
                        "execution_operation": "differential_expression",
                    }
                ],
            },
        },
    )
    assert run_response.status_code == 201
    run = run_response.json()
    step_id = run["steps"][0]["step_id"]

    approved = request_api(
        app,
        "POST",
        f"/api/v1/research/runs/{run['run_id']}/steps/{step_id}/approval",
        {
            "decision": "approve",
            "rationale": "Approve the differential-expression operation only.",
        },
    )
    assert approved.status_code == 200

    attempted_geo_download = request_api(
        app,
        "POST",
        f"/api/v1/research/runs/{run['run_id']}/steps/{step_id}/datasets/geo/GSE12345/download",
    )
    assert attempted_geo_download.status_code == 409
    assert "different scientific operation" in attempted_geo_download.json()["detail"]


class StubVoiceService:
    async def transcribe(self, audio: bytes, *, filename: str, content_type: str):
        assert audio == b"fake-wav"
        assert filename == "research_question.wav"
        assert content_type == "audio/wav"
        return "Investigate the role of OSMR in schizophrenia."

    async def synthesize(self, text: str):
        assert text == "Here is the research update."
        return b"fake-mp3"


def test_voice_api_transcribes_audio_and_synthesizes_assistant_reply(tmp_path) -> None:
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "voice.sqlite3",
        voice_service=StubVoiceService(),
    )

    transcription = request_api(
        app,
        "POST",
        "/api/v1/voice/transcriptions",
        content=b"fake-wav",
        headers={
            "content-type": "audio/wav",
            "x-audio-filename": "research_question.wav",
        },
    )
    assert transcription.status_code == 200
    assert transcription.json()["text"] == "Investigate the role of OSMR in schizophrenia."

    speech = request_api(
        app,
        "POST",
        "/api/v1/voice/speech",
        {"text": "Here is the research update."},
    )
    assert speech.status_code == 200
    assert speech.headers["content-type"] == "audio/mpeg"
    assert speech.content == b"fake-mp3"


def test_voice_api_returns_clear_unconfigured_response(tmp_path) -> None:
    app = create_app(load_from_environment=False, database_path=tmp_path / "voice.sqlite3")

    transcription = request_api(
        app,
        "POST",
        "/api/v1/voice/transcriptions",
        content=b"fake-wav",
        headers={"content-type": "audio/wav"},
    )
    speech = request_api(
        app,
        "POST",
        "/api/v1/voice/speech",
        {"text": "Speak this response."},
    )

    assert transcription.status_code == 503
    assert "OPENRESEARCH_AUDIO_BASE_URL" in transcription.json()["detail"]
    assert speech.status_code == 503


class StreamingStubConversationAgent:
    async def reply(self, messages, *, research_context=None):
        return "A complete fallback reply."

    async def reply_stream(self, messages, *, research_context=None):
        assert messages[-1]["role"] == "user"
        yield "The answer "
        yield "arrives in chunks."


def test_conversation_stream_returns_sse_and_persists_complete_reply(tmp_path) -> None:
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "stream.sqlite3",
        conversation_agent=StreamingStubConversationAgent(),
    )
    case = request_api(
        app,
        "POST",
        "/api/v1/research/cases",
        {"question": "A scoped streaming test question."},
    )
    conversation = request_api(
        app,
        "POST",
        "/api/v1/conversations",
        {"research_id": case.json()["research_id"], "title": "Streaming test"},
    )
    conversation_id = conversation.json()["conversation_id"]

    response = request_api(
        app,
        "POST",
        f"/api/v1/conversations/{conversation_id}/messages/stream",
        {"content": "Show me streaming", "modality": "text"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert '"token": "The answer "' in response.text
    assert '"token": "arrives in chunks."' in response.text
    assert "event: done" in response.text

    history = request_api(
        app,
        "GET",
        f"/api/v1/conversations/{conversation_id}/messages",
    )
    assert [item["role"] for item in history.json()] == ["user", "assistant"]
    assert history.json()[-1]["content"] == "The answer arrives in chunks."


def test_plugin_report_contains_only_sources_linked_to_its_project(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("OPENRESEARCH_ENABLED_PLUGINS", "openresearch.report-generation")
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "project-scoped-report.sqlite3",
    )

    def create_case(question: str) -> str:
        response = request_api(
            app,
            "POST",
            "/api/v1/research/cases",
            {"question": question, "discipline": "biomedical research"},
        )
        assert response.status_code == 201
        return response.json()["research_id"]

    research_a = create_case("Investigate the OSMR pathway in a defined disease context.")
    research_b = create_case("Investigate a separate pathway in another disease context.")

    source_a = request_api(
        app,
        "POST",
        "/api/v1/research/sources",
        {
            "source_type": "journal_article",
            "title": "Project A linked source",
            "doi": "10.1234/project-a-report-source",
        },
    ).json()
    source_b = request_api(
        app,
        "POST",
        "/api/v1/research/sources",
        {
            "source_type": "journal_article",
            "title": "Project B private source",
            "doi": "10.1234/project-b-report-source",
        },
    ).json()

    for research_id, source in ((research_a, source_a), (research_b, source_b)):
        evidence = request_api(
            app,
            "POST",
            "/api/v1/research/evidence",
            {
                "research_id": research_id,
                "source_id": source["source_id"],
                "claim_text": (
                    "A project-specific evidence statement with a cautious interpretation."
                ),
                "claim_type": "association",
                "direction": "unclear",
                "assessment_level": "low",
                "assessment_basis": "A test fixture used only to verify report scoping.",
                "study_design": "unknown",
                "source_locator": "Abstract",
                "limitations": ["Synthetic integration-test content."],
            },
        )
        assert evidence.status_code == 201

    run_response = request_api(
        app,
        "POST",
        "/api/v1/research/runs",
        {
            "research_id": research_a,
            "title": "Project A report run",
            "request": {"question": "Investigate the OSMR pathway in a defined disease context."},
            "plan": {
                "summary": "A minimal report-scoping test plan.",
                "steps": [
                    {
                        "title": "Review project A evidence",
                        "objective": "Keep report content within project A.",
                        "method": "Use only evidence and sources attached to project A.",
                        "approval_required": False,
                    }
                ],
            },
        },
    )
    assert run_response.status_code == 201
    run_id = run_response.json()["run_id"]

    report = request_api(
        app,
        "POST",
        f"/api/v1/plugins/openresearch.report-generation/runs/{run_id}/generate",
    )
    assert report.status_code == 200
    assert "Project A linked source" in report.json()["report"]
    assert "Project B private source" not in report.json()["report"]
    assert report.json()["artifact"]["provenance"]["input_source_ids"] == [source_a["source_id"]]
