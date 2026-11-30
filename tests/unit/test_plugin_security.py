"""Fail-closed plugin authentication and run-to-workspace authorization tests."""

from types import SimpleNamespace
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from openresearch.contracts.identity import (
    AuthenticatedPrincipal,
    WorkspaceKind,
    WorkspaceMembership,
    WorkspaceRole,
)
from openresearch.plugins.security import (
    AuthorizedRunScope,
    require_authenticated_principal,
    require_run_execution_permission,
)

USER_ID = UUID("00000000-0000-4000-8000-000000000001")
RUN_ID = UUID("00000000-0000-4000-8000-000000000002")
RESEARCH_ID = UUID("00000000-0000-4000-8000-000000000003")
WORKSPACE_ID = UUID("00000000-0000-4000-8000-000000000004")


class FakeExecutionStore:
    def get_run(self, run_id: UUID):
        assert run_id == RUN_ID
        return SimpleNamespace(run_id=RUN_ID, research_id=RESEARCH_ID)


def create_app(*, authenticated: bool, workspace_resolver=None) -> FastAPI:
    app = FastAPI()
    app.state.execution_store = FakeExecutionStore()
    if workspace_resolver is not None:
        app.state.project_workspace_resolver = workspace_resolver

    if authenticated:
        principal = AuthenticatedPrincipal(
            user_id=USER_ID,
            memberships=[
                WorkspaceMembership(
                    workspace_id=WORKSPACE_ID,
                    workspace_kind=WorkspaceKind.PERSONAL,
                    role=WorkspaceRole.OWNER,
                )
            ],
        )

        @app.middleware("http")
        async def attach_test_principal(request, call_next):
            request.state.authenticated_principal = principal
            return await call_next(request)

    @app.get(
        "/plugins",
        dependencies=[Depends(require_authenticated_principal)],
    )
    def plugin_status():
        return {"ok": True}

    @app.get("/runs/{run_id}")
    def run_scope(
        scope: Annotated[AuthorizedRunScope, Depends(require_run_execution_permission)],
    ):
        return {"workspace_id": str(scope.workspace_id)}

    return app


def test_plugin_status_fails_closed_when_authentication_is_not_configured() -> None:
    response = TestClient(create_app(authenticated=False)).get("/plugins")
    assert response.status_code == 503
    assert "Keycloak authentication is not configured" in response.json()["detail"]


def test_run_authorization_fails_closed_without_project_workspace_mapping() -> None:
    app = create_app(authenticated=True)
    response = TestClient(app).get(f"/runs/{RUN_ID}")
    assert response.status_code == 503
    assert "mapping is not configured" in response.json()["detail"]


def test_run_authorization_resolves_workspace_and_checks_membership() -> None:
    app = create_app(
        authenticated=True,
        workspace_resolver=lambda research_id: WORKSPACE_ID if research_id == RESEARCH_ID else None,
    )
    response = TestClient(app).get(f"/runs/{RUN_ID}")
    assert response.status_code == 200
    assert response.json()["workspace_id"] == str(WORKSPACE_ID)
