"""Approval-gated AutoDock Vina router; delegates execution to the existing executor."""

from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from openresearch.contracts.docking import DockingRequest
from openresearch.docking.vina import (
    AutoDockVinaDockerExecutor,
    DockingConfigurationError,
    DockingExecutionError,
)
from openresearch.plugins.builtin.dependencies import DockingServices, get_docking_services
from openresearch.plugins.security import AuthorizedRunScope, require_run_execution_permission
from openresearch.storage.artifacts import ArtifactStorageError
from openresearch.storage.execution import WorkflowConflictError, WorkflowNotFoundError

router = APIRouter(tags=["plugin:molecular-docking"])


@router.post("/runs/{run_id}/steps/{step_id}/vina")
async def execute_vina_docking(
    run_id: UUID,
    step_id: UUID,
    request_json: Annotated[str, Form()],
    receptor_file: Annotated[UploadFile, File()],
    ligand_file: Annotated[UploadFile, File()],
    services: Annotated[DockingServices, Depends(get_docking_services)],
    authorized_run: Annotated[AuthorizedRunScope, Depends(require_run_execution_permission)],
):
    """Execute Vina in the existing pinned, isolated Docker runtime after step approval."""
    if authorized_run.run_id != run_id:
        raise HTTPException(status_code=403, detail="Run scope does not match the requested run.")
    try:
        docking_request = DockingRequest.model_validate_json(request_json)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if Path(receptor_file.filename or "").suffix.lower() != ".pdbqt":
        raise HTTPException(status_code=422, detail="Receptor file must use .pdbqt format")
    if Path(ligand_file.filename or "").suffix.lower() != ".pdbqt":
        raise HTTPException(status_code=422, detail="Ligand file must use .pdbqt format")
    if receptor_file.filename == ligand_file.filename:
        raise HTTPException(status_code=422, detail="Receptor and ligand must be different files")
    try:
        executor = AutoDockVinaDockerExecutor()
    except DockingConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    store = services.execution_store
    workspace = services.artifact_workspace
    try:
        store.start_step(run_id, step_id, expected_operation="vina_docking")
    except WorkflowNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except WorkflowConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    try:
        receptor_bytes = await receptor_file.read(100 * 1024 * 1024 + 1)
        ligand_bytes = await ligand_file.read(100 * 1024 * 1024 + 1)
        input_dir = workspace.step_inputs_directory(run_id, step_id)
        receptor_path, _, _ = workspace.save_upload(
            run_id,
            receptor_file.filename or docking_request.receptor_filename,
            receptor_bytes,
            max_bytes=100 * 1024 * 1024,
            preferred_name=docking_request.receptor_filename,
            step_id=step_id,
        )
        ligand_path, _, _ = workspace.save_upload(
            run_id,
            ligand_file.filename or docking_request.ligand_filename,
            ligand_bytes,
            max_bytes=100 * 1024 * 1024,
            preferred_name=docking_request.ligand_filename,
            step_id=step_id,
        )
        receptor_artifact = workspace.register_file(
            store,
            run_id=run_id,
            step_id=step_id,
            kind="protein_structure",
            path=receptor_path,
            provenance={"role": "receptor", "format": "PDBQT"},
        )
        ligand_artifact = workspace.register_file(
            store,
            run_id=run_id,
            step_id=step_id,
            kind="other",
            path=ligand_path,
            provenance={"role": "ligand", "format": "PDBQT"},
        )
        output_dir = workspace.step_outputs_directory(run_id, step_id) / f"attempt-{uuid4().hex}"
        result = await run_in_threadpool(
            executor.run,
            docking_request,
            input_dir=input_dir,
            output_dir=output_dir,
        )
        pose_artifact = workspace.register_file(
            store,
            run_id=run_id,
            step_id=step_id,
            kind="docking_result",
            path=output_dir / result.output_filename,
            provenance={
                "method": result.method,
                "container_image": result.container_image,
                "receptor_sha256": receptor_artifact.sha256,
                "ligand_sha256": ligand_artifact.sha256,
                "justification": docking_request.justification,
                "score_interpretation": result.scientific_caveat,
            },
        )
        log_artifact = None
        log_path = output_dir / result.log_filename
        if log_path.is_file():
            log_artifact = workspace.register_file(
                store,
                run_id=run_id,
                step_id=step_id,
                kind="other",
                path=log_path,
                provenance={"method": result.method, "log": True},
            )
        store.complete_step(
            run_id,
            step_id,
            {
                "best_vina_score_kcal_mol": result.best_affinity_kcal_mol,
                "pose_artifact_id": str(pose_artifact.artifact_id),
                "log_artifact_id": str(log_artifact.artifact_id) if log_artifact else None,
                "elapsed_seconds": result.elapsed_seconds,
                "container_image": result.container_image,
                "scientific_caveat": result.scientific_caveat,
            },
        )
        return {
            "result": result,
            "receptor_artifact": receptor_artifact,
            "ligand_artifact": ligand_artifact,
            "pose_artifact": pose_artifact,
            "log_artifact": log_artifact,
        }
    except ValueError as exc:
        store.fail_step(run_id, step_id, str(exc))
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except DockingExecutionError as exc:
        store.fail_step(run_id, step_id, str(exc))
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except ArtifactStorageError as exc:
        store.fail_step(run_id, step_id, "Docking artifact storage failed")
        raise HTTPException(status_code=500, detail="Docking artifact storage failed") from exc
    except Exception as exc:
        store.fail_step(run_id, step_id, str(exc))
        raise HTTPException(status_code=500, detail="Docking execution failed") from exc
    finally:
        await receptor_file.close()
        await ligand_file.close()
