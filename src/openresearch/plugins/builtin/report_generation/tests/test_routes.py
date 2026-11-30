"""Tests for the namespaced report route and project-scoped dependencies."""

from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient

from openresearch.contracts.identity import AuthenticatedPrincipal
from openresearch.plugins.builtin.dependencies import ReportServices, get_report_services
from openresearch.plugins.builtin.report_generation.routes import router
from openresearch.plugins.security import (
    AuthorizedRunScope,
    require_run_edit_permission,
)

RUN_ID = UUID("00000000-0000-4000-8000-000000000001")
RESEARCH_ID = UUID("00000000-0000-4000-8000-000000000002")
WORKSPACE_ID = UUID("00000000-0000-4000-8000-000000000003")


@dataclass
class FakeArtifact:
    artifact_id: str = "artifact-001"
    run_id: UUID = RUN_ID
    step_id: str | None = None
    kind: str = "report"
    name: str = "research_report.md"
    media_type: str = "text/markdown"
    size_bytes: int = 120
    sha256: str = "a" * 64
    provenance: dict | None = None
    created_at: str = "2026-11-29T12:00:00Z"


class FakeExecutionStore:
    def __init__(self) -> None:
        self.run = SimpleNamespace(
            run_id=RUN_ID,
            research_id=RESEARCH_ID,
            title="Example study",
            status="completed",
            request=SimpleNamespace(
                question="Does the example pathway vary across conditions?",
                discipline="Biomedical research",
                context=None,
                constraints=[],
            ),
            plan=SimpleNamespace(summary="Assess available evidence carefully."),
            steps=[],
        )
        self.events: list[dict] = []

    def get_run(self, run_id: UUID):
        return self.run

    def list_events(self, run_id: UUID):
        return []

    def list_artifacts(self, run_id: UUID):
        return []

    def record_event(self, run_id: UUID, event_type: str, *, detail: dict):
        self.events.append({"run_id": run_id, "event_type": event_type, "detail": detail})


class FakeEvidenceStore:
    def list_evidence(self, *, research_id: UUID, limit: int):
        return []

    def list_sources(self, *, limit: int):
        return []


class FakeWorkspace:
    def __init__(self, root: Path) -> None:
        self.root = root

    def outputs_directory(self, run_id: UUID):
        self.root.mkdir(parents=True, exist_ok=True)
        return self.root

    def register_file(self, execution_store, **kwargs):
        assert kwargs["kind"] == "report"
        assert kwargs["path"].is_file()
        return FakeArtifact(provenance=kwargs["provenance"])


def test_report_route_uses_existing_generator_and_registers_artifact(tmp_path: Path) -> None:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/plugins/openresearch.report-generation")
    execution_store = FakeExecutionStore()
    evidence_store = FakeEvidenceStore()
    workspace = FakeWorkspace(tmp_path)

    app.dependency_overrides[get_report_services] = lambda: ReportServices(
        execution_store=execution_store,
        evidence_store=evidence_store,
        artifact_workspace=workspace,
    )
    app.dependency_overrides[require_run_edit_permission] = lambda: AuthorizedRunScope(
        run_id=RUN_ID,
        research_id=RESEARCH_ID,
        workspace_id=WORKSPACE_ID,
        principal=AuthenticatedPrincipal(user_id=UUID("00000000-0000-4000-8000-000000000004")),
    )

    response = TestClient(app).post(
        f"/api/v1/plugins/openresearch.report-generation/runs/{RUN_ID}/generate"
    )

    assert response.status_code == 200
    payload = response.json()
    assert "Research question" in payload["report"]
    assert payload["artifact"]["sha256"] == "a" * 64
    assert execution_store.events[0]["event_type"] == "report_generated"
