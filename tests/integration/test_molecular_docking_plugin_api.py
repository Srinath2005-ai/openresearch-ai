"""API integration test for approval-gated molecular docking plugin execution."""

import asyncio
import json

import httpx

from openresearch.api.app import create_app
from openresearch.contracts.docking import DockingResult
from openresearch.contracts.identity import VerifiedExternalIdentity
from openresearch.storage.artifacts import ArtifactWorkspace


def attach_test_identity(app) -> None:
    if getattr(app.state, "_test_identity_middleware", False):
        return
    user, _workspace = app.state.identity_store.provision_verified_identity(
        VerifiedExternalIdentity(
            issuer="https://test-idp.local/realms/openresearch",
            subject="docking-plugin-test-user",
            display_name="Docking Plugin Test User",
        )
    )
    principal = app.state.identity_store.load_principal(user.user_id)

    @app.middleware("http")
    async def attach_principal(request, call_next):
        request.state.authenticated_principal = principal
        return await call_next(request)


    app.state._test_identity_middleware = True


def request_api(app, method: str, path: str, payload: dict | None = None):
    attach_test_identity(app)

    async def send_request():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://openresearch.test",
        ) as client:
            return await client.request(method, path, json=payload)

    return asyncio.run(send_request())


def test_docking_plugin_requires_approval_and_registers_provenance(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("OPENRESEARCH_ENABLED_PLUGINS", "openresearch.molecular-docking")

    class FakeExecutor:
        def __init__(self):
            pass

        def run(self, request, *, input_dir, output_dir):
            output_dir.mkdir(parents=True, exist_ok=True)
            (output_dir / "docked_poses.pdbqt").write_text(
                "MODEL 1\\n"
                "ATOM      1  C   LIG A   1       1.000   2.000   3.000  1.00  0.00     0.000 C\\n"
                "ENDMDL\\n",
                encoding="utf-8",
            )
            (output_dir / "vina.log").write_text(
                "  1       -7.5      0.0      0.0\\n", encoding="utf-8"
            )
            return DockingResult(
                receptor_filename=request.receptor_filename,
                ligand_filename=request.ligand_filename,
                output_filename="docked_poses.pdbqt",
                log_filename="vina.log",
                best_affinity_kcal_mol=-7.5,
                exhaustiveness=request.exhaustiveness,
                cpu_count=request.cpu_count,
                elapsed_seconds=0.1,
                container_image="test/vina@sha256:" + "a" * 64,
            )

    monkeypatch.setattr(
        "openresearch.plugins.builtin.molecular_docking.routes.AutoDockVinaDockerExecutor",
        FakeExecutor,
    )
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "docking-plugin.sqlite3",
        artifact_workspace=ArtifactWorkspace(tmp_path / "artifacts"),
    )
    case = request_api(
        app,
        "POST",
        "/api/v1/research/cases",
        {"question": "Investigate a defined protein-ligand binding hypothesis."},
    )
    research_id = case.json()["research_id"]
    run = request_api(
        app,
        "POST",
        "/api/v1/research/runs",
        {
            "research_id": research_id,
            "title": "Approved Vina workflow",
            "request": {"question": "Investigate a defined protein-ligand binding hypothesis."},
            "plan": {
                "summary": "Execute a reviewed docking operation.",
                "steps": [
                    {
                        "title": "Run Vina docking",
                        "objective": "Rank poses for the supplied prepared structures.",
                        "method": "Execute the isolated Vina container against PDBQT inputs.",
                        "execution_operation": "vina_docking",
                        "approval_required": True,
                        "approval_reason": (
                            "External scientific computation requires explicit approval."
                        ),
                    }
                ],
            },
        },
    )
    assert run.status_code == 201
    run_id = run.json()["run_id"]
    step_id = run.json()["steps"][0]["step_id"]

    request_payload = {
        "justification": (
            "The receptor and ligand were prepared, checked for plausible chemistry, "
            "and reviewed for this exploratory pose-ranking exercise."
        ),
        "receptor_filename": "receptor.pdbqt",
        "ligand_filename": "ligand.pdbqt",
        "center_x": 0,
        "center_y": 1,
        "center_z": 2,
        "size_x": 20,
        "size_y": 20,
        "size_z": 20,
        "exhaustiveness": 8,
        "num_modes": 9,
        "cpu_count": 2,
        "timeout_seconds": 120,
    }

    async def post_docking():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://openresearch.test",
        ) as client:
            attach_test_identity(app)
            return await client.post(
                f"/api/v1/plugins/openresearch.molecular-docking/runs/{run_id}/steps/{step_id}/vina",
                data={"request_json": json.dumps(request_payload)},
                files={
                    "receptor_file": (
                        "receptor.pdbqt", b"ATOM receptor\\n", "application/octet-stream"
                    ),
                    "ligand_file": (
                        "ligand.pdbqt", b"ATOM ligand\\n", "application/octet-stream"
                    ),
                },
            )

    unapproved = asyncio.run(post_docking())
    assert unapproved.status_code == 409

    approval = request_api(
        app,
        "POST",
        f"/api/v1/research/runs/{run_id}/steps/{step_id}/approval",
        {
            "decision": "approve",
            "rationale": "Approve the isolated pose-ranking computation for this test project.",
        },
    )
    assert approval.status_code == 200

    executed = asyncio.run(post_docking())
    assert executed.status_code == 200
    assert executed.json()["result"]["best_affinity_kcal_mol"] == -7.5
    assert executed.json()["pose_artifact"]["provenance"]["receptor_sha256"]
    assert executed.json()["pose_artifact"]["provenance"]["ligand_sha256"]
