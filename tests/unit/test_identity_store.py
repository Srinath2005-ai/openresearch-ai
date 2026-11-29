"""Tests for persistent users and personal/organisation workspaces."""

from uuid import uuid4

import pytest

from openresearch.contracts.identity import (
    OrganizationCreateRequest,
    VerifiedExternalIdentity,
    WorkspaceKind,
    WorkspaceRole,
)
from openresearch.security.authorization import (
    AuthorizationError,
    require_workspace_permission,
)
from openresearch.contracts.identity import WorkspacePermission
from openresearch.storage.identity import (
    IdentityNotFoundError,
    SQLiteIdentityStore,
)


@pytest.fixture
def identity_store(tmp_path):
    return SQLiteIdentityStore(tmp_path / "identity.sqlite3")


def verified_identity(
    subject="user-123",
    issuer="https://identity.example.test/",
    display_name="Researcher One",
):
    return VerifiedExternalIdentity(
        issuer=issuer,
        subject=subject,
        display_name=display_name,
    )


def test_provisioning_creates_user_and_personal_workspace(identity_store):
    user, workspace = identity_store.provision_verified_identity(verified_identity())

    assert user.subject == "user-123"
    assert workspace.kind == WorkspaceKind.PERSONAL
    assert workspace.created_by == user.user_id

    principal = identity_store.load_principal(user.user_id)
    assert len(principal.memberships) == 1
    assert principal.memberships[0].workspace_id == workspace.workspace_id
    assert principal.memberships[0].role == WorkspaceRole.OWNER


def test_identity_provisioning_is_idempotent(identity_store):
    first_user, first_workspace = identity_store.provision_verified_identity(
        verified_identity()
    )
    second_user, second_workspace = identity_store.provision_verified_identity(
        verified_identity(display_name="Updated Name")
    )

    assert first_user.user_id == second_user.user_id
    assert first_workspace.workspace_id == second_workspace.workspace_id
    assert second_user.display_name == "Updated Name"
    assert second_workspace.name == "Researcher One's workspace"
    assert len(identity_store.list_memberships(first_user.user_id)) == 1


def test_external_subject_is_scoped_by_issuer(identity_store):
    user_a, _ = identity_store.provision_verified_identity(
        verified_identity(issuer="https://issuer-a.example.test/")
    )
    user_b, _ = identity_store.provision_verified_identity(
        verified_identity(issuer="https://issuer-b.example.test/")
    )

    assert user_a.user_id != user_b.user_id


def test_create_organization_adds_owner_membership(identity_store):
    user, _ = identity_store.provision_verified_identity(verified_identity())
    organization = identity_store.create_organization(
        user.user_id,
        OrganizationCreateRequest(name="Neuroscience Laboratory"),
    )

    principal = identity_store.load_principal(user.user_id)
    membership = next(
        item for item in principal.memberships if item.workspace_id == organization.workspace_id
    )
    assert organization.kind == WorkspaceKind.ORGANIZATION
    assert membership.role == WorkspaceRole.OWNER


def test_missing_user_cannot_create_organization(identity_store):
    with pytest.raises(IdentityNotFoundError):
        identity_store.create_organization(
            uuid4(),
            OrganizationCreateRequest(name="Unknown Laboratory"),
        )


def test_organization_isolation_between_users(identity_store):
    user_a, _ = identity_store.provision_verified_identity(
        verified_identity(subject="researcher-a")
    )
    user_b, _ = identity_store.provision_verified_identity(
        verified_identity(subject="researcher-b")
    )
    organization = identity_store.create_organization(
        user_a.user_id,
        OrganizationCreateRequest(name="Private Laboratory"),
    )

    principal_b = identity_store.load_principal(user_b.user_id)
    with pytest.raises(AuthorizationError):
        require_workspace_permission(
            principal_b,
            organization.workspace_id,
            WorkspacePermission.READ_WORKSPACE,
        )


def test_personal_workspaces_are_separate(identity_store):
    user_a, workspace_a = identity_store.provision_verified_identity(
        verified_identity(subject="researcher-a")
    )
    user_b, workspace_b = identity_store.provision_verified_identity(
        verified_identity(subject="researcher-b")
    )

    assert user_a.user_id != user_b.user_id
    assert workspace_a.workspace_id != workspace_b.workspace_id


def test_workspace_contract_rejects_invalid_identity_issuer():
    with pytest.raises(ValueError):
        VerifiedExternalIdentity(
            issuer="not-a-url",
            subject="user-123",
        )
