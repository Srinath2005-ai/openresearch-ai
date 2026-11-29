"""Integration coverage for Vina approval gating and artifact provenance."""

import asyncio
import hashlib
from pathlib import Path

import httpx

from openresearch.api.app import create_app
from openresearch.contracts.docking import DockingRequest, DockingResult
from openresearch.storage.artifacts import ArtifactWorkspace


def request_api(app, method: str, path: str, payload: dict | None = None):
    async def send():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://openresearch.test",
        ) as client:
            return await client.request(method, path, json=payload)

    return asyncio.run(send())


def request_vina(
    app,
    run_id: str,
    step_id: str,
    request: DockingRequest,
    receptor: bytes,
    ligand: bytes,
):
    async def send():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://openresearch.test",
        ) as client:
            return await client.post(
                f"/api/v1/research/runs/{run_id}/steps/{step_id}/docking/vina",
                data={"request_json": request.model_dump_json()},
                files={
                    "receptor_file": ("receptor.pdbqt", receptor, "application/octet-stream"),
                    "ligand_file": ("ligand.pdbqt", ligand, "application/octet-stream"),
                },
            )

    return asyncio.run(send())


def create_vina_step(app) -> tuple[str, str]:
    case_response = request_api(
        app,
        "POST",
        "/api/v1/research/cases",
        {"question": "Evaluate a justified receptor-ligand docking hypothesis."},
    )
    assert case_response.status_code == 201
    research_id = case_response.json()["research_id"]

    run_response = request_api(
        app,
        "POST",
        "/api/v1/research/runs",
        {
            "research_id": research_id,
            "title": "Vina approval QA",
            "request": {"question": "Evaluate a justified receptor-ligand docking hypothesis."},
            "plan": {
                "summary": "Run Vina only after reviewing the exact proposed work.",
                "steps": [
                    {
                        "title": "Run molecular docking",
                        "objective": "Evaluate a bounded receptor-ligand pose hypothesis.",
                        "method": "Run AutoDock Vina using reviewed PDBQT inputs and a bounded grid.",
                        "approval_required": True,
                        "approval_reason": "Review docking inputs, parameters, and compute use.",
                        "execution_operation": "vina_docking",
                    }
                ],
            },
        },
    )
    assert run_response.status_code == 201
    run = run_response.json()
    return run["run_id"], run["steps"][0]["step_id"]


def approve_step(app, run_id: str, step_id: str) -> None:
    response = request_api(
        app,
        "POST",
        f"/api/v1/research/runs/{run_id}/steps/{step_id}/approval",
        {
            "decision": "approve",
            "rationale": "Approve this Vina step for QA.",
        },
    )
    assert response.status_code == 200


def valid_docking_request() -> DockingRequest:
    return DockingRequest(
        justification=(
            "The receptor and ligand were prepared and reviewed, and this exploratory "
            "docking hypothesis has a defensible binding-site grid."
        ),
        receptor_filename="receptor.pdbqt",
        ligand_filename="ligand.pdbqt",
        center_x=0,
        center_y=1,
        center_z=2,
        size_x=20,
        size_y=20,
        size_z=20,
        exhaustiveness=8,
        num_modes=9,
        cpu_count=2,
    )


class StubVinaExecutor:
    def __init__(self):
        self.calls = 0

    def run(self, request, *, input_dir, output_dir):
        self.calls += 1
        output_path = Path(output_dir) / "docked_poses.pdbqt"
        log_path = Path(output_dir) / "vina.log"
        output_path.write_text("MODEL 1\nENDMDL\n", encoding="utf-8")
        log_path.write_text("  1       -7.1      0.0      0.0\n", encoding="utf-8")
        return DockingResult(
            receptor_filename=request.receptor_filename,
            ligand_filename=request.ligand_filename,
            output_filename=output_path.name,
            log_filename=log_path.name,
            best_affinity_kcal_mol=-7.1,
            exhaustiveness=request.exhaustiveness,
            cpu_count=request.cpu_count,
            elapsed_seconds=0.01,
            container_image="autodock/vina@sha256:" + "a" * 64,
        )


def test_vina_endpoint_rejects_execution_before_step_approval(tmp_path, monkeypatch):
    executor = StubVinaExecutor()
    monkeypatch.setattr("openresearch.api.app.AutoDockVinaDockerExecutor", lambda: executor)
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "vina-pending.sqlite3",
        artifact_workspace=ArtifactWorkspace(tmp_path / "artifacts-pending"),
    )
    run_id, step_id = create_vina_step(app)

    response = request_vina(
        app,
        run_id,
        step_id,
        valid_docking_request(),
        b"RECEPTOR PDBQT",
        b"LIGAND PDBQT",
    )

    assert response.status_code == 409
    assert executor.calls == 0


def test_vina_execution_rejects_approval_without_a_bound_input_manifest(tmp_path, monkeypatch):
    """An operation-level approval must not authorize arbitrary runtime parameters."""
    executor = StubVinaExecutor()
    monkeypatch.setattr("openresearch.api.app.AutoDockVinaDockerExecutor", lambda: executor)
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "vina-unbound.sqlite3",
        artifact_workspace=ArtifactWorkspace(tmp_path / "artifacts-unbound"),
    )
    run_id, step_id = create_vina_step(app)
    approve_step(app, run_id, step_id)

    unbound_parameters = valid_docking_request().model_copy(
        update={"center_x": 73.0, "exhaustiveness": 64}
    )
    response = request_vina(
        app,
        run_id,
        step_id,
        unbound_parameters,
        b"RECEPTOR PDBQT",
        b"LIGAND PDBQT",
    )

    assert response.status_code == 409, (
        "Execution accepted parameters that were not included in an immutable approval "
        "manifest; the current operation-name check is insufficient"
    )
    assert executor.calls == 0


def test_vina_artifacts_record_input_checksums_and_execution_provenance(tmp_path, monkeypatch):
    executor = StubVinaExecutor()
    monkeypatch.setattr("openresearch.api.app.AutoDockVinaDockerExecutor", lambda: executor)
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "vina-approved.sqlite3",
        artifact_workspace=ArtifactWorkspace(tmp_path / "artifacts-approved"),
    )
    run_id, step_id = create_vina_step(app)
    approve_step(app, run_id, step_id)

    receptor = b"RECEPTOR PDBQT CONTENT"
    ligand = b"LIGAND PDBQT CONTENT"
    response = request_vina(
        app,
        run_id,
        step_id,
        valid_docking_request(),
        receptor,
        ligand,
    )

    assert response.status_code == 200
    assert executor.calls == 1
    payload = response.json()
    assert payload["receptor_artifact"]["sha256"] == hashlib.sha256(receptor).hexdigest()
    assert payload["ligand_artifact"]["sha256"] == hashlib.sha256(ligand).hexdigest()
    pose_provenance = payload["pose_artifact"]["provenance"]
    assert pose_provenance["receptor_sha256"] == hashlib.sha256(receptor).hexdigest()
    assert pose_provenance["ligand_sha256"] == hashlib.sha256(ligand).hexdigest()
    assert pose_provenance["justification"] == valid_docking_request().justification
    assert pose_provenance["container_image"] == "autodock/vina@sha256:" + "a" * 64


def test_vina_endpoint_rejects_non_pdbqt_upload_before_executor(tmp_path, monkeypatch):
    executor = StubVinaExecutor()
    monkeypatch.setattr("openresearch.api.app.AutoDockVinaDockerExecutor", lambda: executor)
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "vina-invalid.sqlite3",
        artifact_workspace=ArtifactWorkspace(tmp_path / "artifacts-invalid"),
    )
    run_id, step_id = create_vina_step(app)

    async def send():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://openresearch.test",
        ) as client:
            return await client.post(
                f"/api/v1/research/runs/{run_id}/steps/{step_id}/docking/vina",
                data={"request_json": valid_docking_request().model_dump_json()},
                files={
                    "receptor_file": ("receptor.txt", b"not pdbqt", "text/plain"),
                    "ligand_file": ("ligand.pdbqt", b"LIGAND PDBQT", "application/octet-stream"),
                },
            )

    response = asyncio.run(send())
    assert response.status_code == 422
    assert executor.calls == 0
