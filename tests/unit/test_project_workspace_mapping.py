from uuid import uuid4

import pytest

from openresearch.contracts.identity import VerifiedExternalIdentity
from openresearch.storage.identity import IdentityConflictError, SQLiteIdentityStore


def test_research_project_workspace_mapping_is_persisted_and_immutable(tmp_path):
    store = SQLiteIdentityStore(tmp_path / "identity.sqlite3")
    user, workspace = store.provision_verified_identity(
        VerifiedExternalIdentity(
            issuer="https://sso.example.test/realms/openresearch",
            subject="subject-1",
            display_name="Researcher",
        )
    )
    research_id = uuid4()

    store.assign_project_workspace(research_id, workspace.workspace_id, user.user_id)

    assert store.resolve_project_workspace(research_id) == workspace.workspace_id
    # Idempotent retries are safe.
    store.assign_project_workspace(research_id, workspace.workspace_id, user.user_id)

    other_user, other_workspace = store.provision_verified_identity(
        VerifiedExternalIdentity(
            issuer="https://sso.example.test/realms/openresearch",
            subject="subject-2",
            display_name="Another researcher",
        )
    )
    with pytest.raises(IdentityConflictError):
        store.assign_project_workspace(
            research_id, other_workspace.workspace_id, other_user.user_id
        )


def test_unmapped_legacy_project_has_no_workspace(tmp_path):
    store = SQLiteIdentityStore(tmp_path / "identity.sqlite3")
    assert store.resolve_project_workspace(uuid4()) is None
