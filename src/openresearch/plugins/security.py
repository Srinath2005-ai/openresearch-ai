"""Core plugin authentication and project authorization dependencies.

A trusted OIDC/session adapter must set request.state.authenticated_principal after
validating the external identity. Research-case to workspace resolution must be
provided by the core data layer. Missing either integration fails closed.
"""
from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException, Request

from openresearch.contracts.identity import (
    AuthenticatedPrincipal,
    WorkspacePermission,
)
from openresearch.security.authorization import AuthorizationError, require_workspace_permission
from openresearch.storage.execution import WorkflowNotFoundError


@dataclass(frozen=True, slots=True)
class AuthorizedRunScope:
    run_id: UUID
    research_id: UUID
    workspace_id: UUID
    principal: AuthenticatedPrincipal


def require_authenticated_principal(request: Request) -> AuthenticatedPrincipal:
    """Return only a principal attached by trusted authentication middleware."""
    principal = getattr(request.state, "authenticated_principal", None)
    if not isinstance(principal, AuthenticatedPrincipal):
        raise HTTPException(status_code=401, detail="Authentication is required.")
    return principal


def require_run_project_permission(
    request: Request,
    run_id: UUID,
    permission: WorkspacePermission,
) -> AuthorizedRunScope:
    """Resolve run -> project -> workspace, then enforce the requested RBAC permission."""
    principal = require_authenticated_principal(request)
    store = getattr(request.app.state, "execution_store", None)
    if store is None:
        raise HTTPException(status_code=503, detail="Research execution storage is unavailable.")
    try:
        run = store.get_run(run_id)
    except WorkflowNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Research run does not exist.") from exc

    resolver = getattr(request.app.state, "project_workspace_resolver", None)
    if not callable(resolver):
        raise HTTPException(
            status_code=503,
            detail="Project-to-workspace authorization mapping is not configured.",
        )
    workspace_id = resolver(run.research_id)
    if not isinstance(workspace_id, UUID):
        raise HTTPException(status_code=404, detail="Research project is not available.")
    try:
        require_workspace_permission(principal, workspace_id, permission)
    except AuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return AuthorizedRunScope(
        run_id=run.run_id,
        research_id=run.research_id,
        workspace_id=workspace_id,
        principal=principal,
    )


def require_run_execution_permission(
    request: Request, run_id: UUID
) -> AuthorizedRunScope:
    """Authorize execution against the workspace that owns this exact run."""
    return require_run_project_permission(
        request, run_id, WorkspacePermission.EXECUTE_RESEARCH_RUN
    )


def require_run_read_permission(request: Request, run_id: UUID) -> AuthorizedRunScope:
    """Authorize read access against the workspace that owns this exact run."""
    return require_run_project_permission(request, run_id, WorkspacePermission.READ_PROJECT)


def require_run_edit_permission(request: Request, run_id: UUID) -> AuthorizedRunScope:
    """Authorize project-scoped report/artifact writes."""
    return require_run_project_permission(request, run_id, WorkspacePermission.EDIT_PROJECT)
