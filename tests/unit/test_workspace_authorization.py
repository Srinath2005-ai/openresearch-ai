"""Tests for workspace identity contracts and role-based permissions."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from openresearch.contracts.identity import (
    AuthenticatedPrincipal,
    MembershipStatus,
    WorkspaceKind,
    WorkspaceMembership,
    WorkspacePermission,
    WorkspaceRole,
)
from openresearch.security.authorization import (
    AuthorizationError,
    require_workspace_permission,
)


@pytest.fixture
def workspace_id():
    return uuid4()


def make_principal(workspace_id, role, status=MembershipStatus.ACTIVE):
    return AuthenticatedPrincipal(
        user_id=uuid4(),
        memberships=[
            WorkspaceMembership(
                workspace_id=workspace_id,
                workspace_kind=WorkspaceKind.ORGANIZATION,
                role=role,
                status=status,
            )
        ],
    )


def test_string_enums_render_their_serialized_values():
    assert str(WorkspaceKind.PERSONAL) == "personal"
    assert str(WorkspaceRole.RESEARCHER) == "researcher"
    assert str(MembershipStatus.ACTIVE) == "active"
    assert str(WorkspacePermission.READ_PROJECT) == "read_project"


def test_owner_can_perform_every_workspace_permission(workspace_id):
    principal = make_principal(workspace_id, WorkspaceRole.OWNER)

    for permission in WorkspacePermission:
        membership = require_workspace_permission(principal, workspace_id, permission)
        assert membership.role == WorkspaceRole.OWNER


def test_admin_can_manage_members_but_not_owner_only_operations(workspace_id):
    principal = make_principal(workspace_id, WorkspaceRole.ADMIN)

    membership = require_workspace_permission(
        principal, workspace_id, WorkspacePermission.MANAGE_MEMBERS
    )
    assert membership.role == WorkspaceRole.ADMIN

    with pytest.raises(AuthorizationError):
        require_workspace_permission(
            principal, workspace_id, WorkspacePermission.MANAGE_WORKSPACE_SETTINGS
        )

    with pytest.raises(AuthorizationError):
        require_workspace_permission(
            principal, workspace_id, WorkspacePermission.DELETE_ARTIFACT
        )


def test_researcher_can_run_research_but_cannot_manage_members(workspace_id):
    principal = make_principal(workspace_id, WorkspaceRole.RESEARCHER)

    require_workspace_permission(
        principal, workspace_id, WorkspacePermission.EXECUTE_RESEARCH_RUN
    )
    require_workspace_permission(
        principal, workspace_id, WorkspacePermission.DECIDE_APPROVAL
    )

    with pytest.raises(AuthorizationError):
        require_workspace_permission(
            principal, workspace_id, WorkspacePermission.MANAGE_MEMBERS
        )


def test_viewer_is_read_only(workspace_id):
    principal = make_principal(workspace_id, WorkspaceRole.VIEWER)

    require_workspace_permission(
        principal, workspace_id, WorkspacePermission.READ_PROJECT
    )
    require_workspace_permission(
        principal, workspace_id, WorkspacePermission.READ_ARTIFACT
    )

    with pytest.raises(AuthorizationError):
        require_workspace_permission(
            principal, workspace_id, WorkspacePermission.EDIT_PROJECT
        )

    with pytest.raises(AuthorizationError):
        require_workspace_permission(
            principal, workspace_id, WorkspacePermission.EXECUTE_RESEARCH_RUN
        )


@pytest.mark.parametrize(
    "status",
    [MembershipStatus.INVITED, MembershipStatus.SUSPENDED],
)
def test_inactive_membership_is_denied(workspace_id, status):
    principal = make_principal(workspace_id, WorkspaceRole.OWNER, status)

    with pytest.raises(AuthorizationError):
        require_workspace_permission(
            principal, workspace_id, WorkspacePermission.READ_WORKSPACE
        )


def test_membership_in_another_workspace_does_not_grant_access(workspace_id):
    principal = make_principal(uuid4(), WorkspaceRole.OWNER)

    with pytest.raises(AuthorizationError):
        require_workspace_permission(
            principal, workspace_id, WorkspacePermission.READ_WORKSPACE
        )


def test_principal_rejects_duplicate_workspace_memberships(workspace_id):
    membership = WorkspaceMembership(
        workspace_id=workspace_id,
        workspace_kind=WorkspaceKind.PERSONAL,
        role=WorkspaceRole.OWNER,
    )

    with pytest.raises(ValidationError, match="duplicate memberships"):
        AuthenticatedPrincipal(
            user_id=uuid4(),
            memberships=[membership, membership],
        )


def test_identity_contract_rejects_unexpected_fields(workspace_id):
    with pytest.raises(ValidationError):
        WorkspaceMembership(
            workspace_id=workspace_id,
            workspace_kind=WorkspaceKind.PERSONAL,
            role=WorkspaceRole.OWNER,
            is_admin=True,
        )
