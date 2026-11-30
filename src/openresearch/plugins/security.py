"""Core authentication and project/workspace authorization dependencies.

Keycloak access tokens are verified by the core before a principal is provisioned.
No request-supplied identity header or body field is accepted as authentication.
"""

import ipaddress
import os
from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException, Request

from openresearch.contracts.identity import (
    AuthenticatedPrincipal,
    VerifiedExternalIdentity,
    WorkspacePermission,
)
from openresearch.security.authorization import AuthorizationError, require_workspace_permission
from openresearch.security.keycloak import (
    KeycloakAuthenticationError,
    KeycloakOIDCVerifier,
)
from openresearch.storage.execution import WorkflowNotFoundError
from openresearch.storage.identity import IdentityConflictError, IdentityNotFoundError


@dataclass(frozen=True, slots=True)
class AuthorizedRunScope:
    run_id: UUID
    research_id: UUID
    workspace_id: UUID
    principal: AuthenticatedPrincipal


@dataclass(frozen=True, slots=True)
class AuthorizedProjectScope:
    research_id: UUID
    workspace_id: UUID
    principal: AuthenticatedPrincipal


def require_project_permission(
    request: Request,
    research_id: UUID,
    permission: WorkspacePermission,
) -> AuthorizedProjectScope:
    """Resolve project -> workspace and enforce the requested permission."""
    principal = require_authenticated_principal(request)
    resolver = getattr(request.app.state, "project_workspace_resolver", None)
    if not callable(resolver):
        raise HTTPException(
            status_code=503,
            detail="Project-to-workspace authorization mapping is not configured.",
        )
    workspace_id = resolver(research_id)
    if not isinstance(workspace_id, UUID):
        raise HTTPException(status_code=404, detail="Research project is not available.")
    selected_workspace = request.headers.get("x-workspace-id", "").strip()
    if selected_workspace and selected_workspace != str(workspace_id):
        raise HTTPException(
            status_code=403,
            detail="The project is outside the selected workspace.",
        )
    try:
        require_workspace_permission(principal, workspace_id, permission)
    except AuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return AuthorizedProjectScope(
        research_id=research_id,
        workspace_id=workspace_id,
        principal=principal,
    )


def require_authenticated_principal(request: Request) -> AuthenticatedPrincipal:
    """Resolve a configured loopback-only dev identity or a verified OIDC principal."""
    cached = getattr(request.state, "authenticated_principal", None)
    if isinstance(cached, AuthenticatedPrincipal):
        return cached

    verifier = getattr(request.app.state, "keycloak_verifier", None)
    identity_store = getattr(request.app.state, "identity_store", None)
    if getattr(request.app.state, "dev_identity_enabled", False):
        client_host = request.client.host if request.client else ""
        try:
            is_loopback = ipaddress.ip_address(client_host).is_loopback
        except ValueError:
            is_loopback = False
        if not is_loopback:
            raise HTTPException(
                status_code=403,
                detail="The configured development identity is available only to loopback clients.",
            )
        if identity_store is None:
            raise HTTPException(status_code=503, detail="Local identity storage is unavailable.")
        try:
            subject = os.getenv("OPENRESEARCH_DEV_IDENTITY_SUBJECT", "local-development-user")
            user, _workspace = identity_store.provision_local_development_identity(
                subject=subject,
                display_name=getattr(request.app.state, "dev_identity_name", "Local development"),
            )
            principal = identity_store.load_principal(user.user_id)
        except (IdentityConflictError, IdentityNotFoundError, ValueError) as exc:
            raise HTTPException(
                status_code=503, detail="Local development identity could not be provisioned."
            ) from exc
        request.state.authenticated_principal = principal
        return principal
    if not isinstance(verifier, KeycloakOIDCVerifier) or identity_store is None:
        raise HTTPException(
            status_code=503,
            detail="Keycloak authentication is not configured on this server.",
        )

    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="A Keycloak bearer access token is required.")

    try:
        claims = verifier.verify_access_token(token.strip())
        identity = VerifiedExternalIdentity(
            issuer=claims["iss"],
            subject=claims["sub"],
            display_name=claims.get("name") or claims.get("preferred_username"),
        )
        user, _personal_workspace = identity_store.provision_verified_identity(identity)
        principal = identity_store.load_principal(user.user_id)
    except KeycloakAuthenticationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except (IdentityConflictError, IdentityNotFoundError, ValueError) as exc:
        raise HTTPException(
            status_code=403, detail="Identity provisioning is unavailable."
        ) from exc

    request.state.authenticated_principal = principal
    return principal


def require_active_workspace(request: Request) -> UUID:
    """Require an explicit workspace selection and active membership for plugin APIs."""
    principal = require_authenticated_principal(request)
    raw_workspace_id = request.headers.get("x-workspace-id", "").strip()
    if not raw_workspace_id:
        active_ids = [
            item.workspace_id for item in principal.memberships if item.status.value == "active"
        ]
        if len(active_ids) != 1:
            raise HTTPException(
                status_code=400,
                detail="Select a workspace with the X-Workspace-ID header.",
            )
        workspace_id = active_ids[0]
    else:
        try:
            workspace_id = UUID(raw_workspace_id)
        except (TypeError, ValueError) as exc:
            raise HTTPException(
                status_code=400,
                detail="X-Workspace-ID must be a valid UUID.",
            ) from exc
    try:
        require_workspace_permission(principal, workspace_id, WorkspacePermission.READ_PROJECT)
    except AuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return workspace_id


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


def require_run_execution_permission(request: Request, run_id: UUID) -> AuthorizedRunScope:
    """Authorize execution against the workspace that owns this exact run."""
    return require_run_project_permission(request, run_id, WorkspacePermission.EXECUTE_RESEARCH_RUN)


def require_run_read_permission(request: Request, run_id: UUID) -> AuthorizedRunScope:
    """Authorize read access against the workspace that owns this exact run."""
    return require_run_project_permission(request, run_id, WorkspacePermission.READ_PROJECT)


def require_run_edit_permission(request: Request, run_id: UUID) -> AuthorizedRunScope:
    """Authorize project-scoped report/artifact writes."""
    return require_run_project_permission(request, run_id, WorkspacePermission.EDIT_PROJECT)
