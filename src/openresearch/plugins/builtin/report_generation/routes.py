"""Namespaced report adapter that delegates scientific synthesis to the existing generator."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from openresearch.plugins.builtin.dependencies import ReportServices, get_report_services
from openresearch.plugins.security import AuthorizedRunScope, require_run_edit_permission
from openresearch.reports.generator import build_research_report
from openresearch.storage.artifacts import ArtifactStorageError
from openresearch.storage.execution import WorkflowNotFoundError

router = APIRouter(tags=["plugin:report-generation"])


@router.post("/runs/{run_id}/generate")
def generate_report(
    run_id: UUID,
    services: Annotated[ReportServices, Depends(get_report_services)],
    authorized_run: Annotated[AuthorizedRunScope, Depends(require_run_edit_permission)],
) -> dict:
    """Generate a traceable Markdown report and register it in the existing run workspace."""
    if authorized_run.run_id != run_id:
        raise HTTPException(status_code=403, detail="Run scope does not match the requested run.")
    state = services
    required = ("execution_store", "evidence_store", "artifact_workspace")
    if any(getattr(state, name, None) is None for name in required):
        raise HTTPException(status_code=503, detail="Report workspace is unavailable")
    try:
        run = state.execution_store.get_run(run_id)
    except WorkflowNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    evidence = state.evidence_store.list_evidence(research_id=run.research_id, limit=200)
    sources = state.evidence_store.list_sources_for_research(run.research_id, limit=500)
    events = state.execution_store.list_events(run_id)
    artifacts_before_report = state.execution_store.list_artifacts(run_id)
    markdown = build_research_report(
        run,
        evidence=evidence,
        sources=sources,
        events=events,
        artifacts=artifacts_before_report,
    )
    output_dir = state.artifact_workspace.outputs_directory(run_id)
    report_path = output_dir / "research_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    try:
        artifact = state.artifact_workspace.register_file(
            state.execution_store,
            run_id=run_id,
            step_id=None,
            kind="report",
            path=report_path,
            provenance={
                "generator": "OpenResearch AI template report generator",
                "research_id": str(run.research_id),
                "run_id": str(run.run_id),
                "input_evidence_ids": [str(item.evidence_id) for item in evidence],
                "input_source_ids": [str(item.source_id) for item in sources],
                "input_artifact_ids": [str(item.artifact_id) for item in artifacts_before_report],
                "included_evidence_count": len(evidence),
                "included_source_count": len(sources),
                "included_event_count": len(events),
                "run_status_at_generation": run.status,
            },
        )
    except ArtifactStorageError as exc:
        raise HTTPException(status_code=500, detail="Report artifact registration failed") from exc

    state.execution_store.record_event(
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
