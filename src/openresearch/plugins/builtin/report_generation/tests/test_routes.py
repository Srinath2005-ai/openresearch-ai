from dataclasses import dataclass
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from openresearch.plugins.builtin.report_generation.routes import router


RUN_ID = "00000000-0000-4000-8000-000000000001"


@dataclass
class FakeArtifact:
    artifact_id: str = "artifact-001"
    run_id: str = RUN_ID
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
            research_id="00000000-0000-4000-8000-000000000002",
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

    def get_run(self, run_id):
        return self.run

    def list_events(self, run_id):
        return []

    def list_artifacts(self, run_id):
        return []

    def record_event(self, run_id, event_type: str, *, detail: dict):
        self.events.append({"run_id": run_id, "event_type": event_type, "detail": detail})


class FakeEvidenceStore:
    def list_evidence(self, *, research_id, limit: int):
        return []

    def list_sources(self, *, limit: int):
        return []


class FakeWorkspace:
    def __init__(self, root) -> None:
        self.root = root

    def outputs_directory(self, run_id):
        self.root.mkdir(parents=True, exist_ok=True)
        return self.root

    def register_file(self, execution_store, **kwargs):
        assert kwargs["kind"] == "report"
        assert kwargs["path"].is_file()
        return FakeArtifact(provenance=kwargs["provenance"])


def test_report_route_uses_existing_generator_and_registers_artifact(tmp_path) -> None:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/plugins/openresearch.report_generation")
    app.state.execution_store = FakeExecutionStore()
    app.state.evidence_store = FakeEvidenceStore()
    app.state.artifact_workspace = FakeWorkspace(tmp_path)

    response = TestClient(app).post(
        f"/api/v1/plugins/openresearch.report_generation/runs/{RUN_ID}/generate"
    )

    assert response.status_code == 200
    payload = response.json()
    assert "Research question" in payload["report"]
    assert payload["artifact"]["sha256"] == "a" * 64
    assert app.state.execution_store.events[0]["event_type"] == "report_generated"
