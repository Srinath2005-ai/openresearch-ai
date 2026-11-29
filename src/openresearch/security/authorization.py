"""Deterministic workspace role-based access control."""

from uuid import UUID

from openresearch.contracts.identity import (
    AuthenticatedPrincipal,
    MembershipStatus,
    WorkspaceMembership,
    WorkspacePermission,
    WorkspaceRole,
)


class AuthorizationError(PermissionError):
    """Raised when a verified principal lacks access to a workspace operation."""


_OWNER_PERMISSIONS = frozenset(WorkspacePermission)
_ROLE_PERMISSIONS: dict[WorkspaceRole, frozenset[WorkspacePermission]] = {
    WorkspaceRole.OWNER: _OWNER_PERMISSIONS,
    WorkspaceRole.ADMIN: frozenset(
        {
            WorkspacePermission.READ_WORKSPACE,
            WorkspacePermission.MANAGE_MEMBERS,
            WorkspacePermission.CREATE_PROJECT,
            WorkspacePermission.READ_PROJECT,
            WorkspacePermission.EDIT_PROJECT,
            WorkspacePermission.CREATE_RESEARCH_RUN,
            WorkspacePermission.EXECUTE_RESEARCH_RUN,
            WorkspacePermission.DECIDE_APPROVAL,
            WorkspacePermission.READ_ARTIFACT,
        }
    ),
    WorkspaceRole.RESEARCHER: frozenset(
        {
            WorkspacePermission.READ_WORKSPACE,
            WorkspacePermission.CREATE_PROJECT,
            WorkspacePermission.READ_PROJECT,
            WorkspacePermission.EDIT_PROJECT,
            WorkspacePermission.CREATE_RESEARCH_RUN,
            WorkspacePermission.EXECUTE_RESEARCH_RUN,
            WorkspacePermission.DECIDE_APPROVAL,
            WorkspacePermission.READ_ARTIFACT,
        }
    ),
    WorkspaceRole.VIEWER: frozenset(
        {
            WorkspacePermission.READ_WORKSPACE,
            WorkspacePermission.READ_PROJECT,
            WorkspacePermission.READ_ARTIFACT,
        }
    ),
}


def require_workspace_permission(
    principal: AuthenticatedPrincipal,
    workspace_id: UUID,
    permission: WorkspacePermission,
) -> WorkspaceMembership:
    """Return the active membership when its role grants permission.

    Missing, invited, suspended, and insufficient memberships deliberately raise
    the same exception so callers do not disclose workspace membership information.
    """
    membership = next(
        (
            item
            for item in principal.memberships
            if item.workspace_id == workspace_id and item.status == MembershipStatus.ACTIVE
        ),
        None,
    )
    if membership is None or permission not in _ROLE_PERMISSIONS[membership.role]:
        raise AuthorizationError("Not authorized to perform this operation in the workspace")
    return membership
