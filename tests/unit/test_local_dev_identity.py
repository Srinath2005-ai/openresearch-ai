"""Tests for the explicitly configured, loopback-only local development identity."""

import os
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from openresearch.plugins.security import require_authenticated_principal
from openresearch.storage.identity import SQLiteIdentityStore


def test_local_development_identity_is_stable_and_workspace_scoped(tmp_path):
    store = SQLiteIdentityStore(tmp_path / "identity.sqlite3")

    first_user, first_workspace = store.provision_local_development_identity(
        subject="local-researcher",
        display_name="Local Researcher",
    )
    second_user, second_workspace = store.provision_local_development_identity(
        subject="local-researcher",
        display_name="Local Researcher",
    )

    assert first_user.user_id == second_user.user_id
    assert first_workspace.workspace_id == second_workspace.workspace_id
    principal = store.load_principal(first_user.user_id)
    assert len(principal.memberships) == 1
    assert principal.memberships[0].workspace_id == first_workspace.workspace_id


def test_dev_identity_ignores_request_identity_headers_and_rejects_remote_clients(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("OPENRESEARCH_DEV_IDENTITY_SUBJECT", "configured-test-user")
    app = FastAPI()
    app.state.identity_store = SQLiteIdentityStore(tmp_path / "identity.sqlite3")
    app.state.dev_identity_enabled = True
    app.state.dev_identity_name = "Configured Test User"

    @app.get("/whoami")
    def whoami(
        principal: Annotated[object, Depends(require_authenticated_principal)],
    ):
        return {"user_id": str(principal.user_id)}

    remote = TestClient(app, client=("203.0.113.10", 12345)).get(
        "/whoami",
        headers={"X-User-ID": "attacker-selected-user"},
    )
    assert remote.status_code == 403

    local = TestClient(app, client=("127.0.0.1", 12345)).get(
        "/whoami",
        headers={"X-User-ID": "attacker-selected-user"},
    )
    assert local.status_code == 200
    user, _ = app.state.identity_store.provision_local_development_identity(
        subject="configured-test-user",
        display_name="Configured Test User",
    )
    assert local.json()["user_id"] == str(user.user_id)
