"""Project-level authorization must not collapse to workspace membership."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient

from openresearch.contracts.identity import (
    AuthenticatedPrincipal,
    WorkspaceKind,
    WorkspaceMembership,
    WorkspacePermission,
    WorkspaceRole,
)
from openresearch.plugins.security import (
    AuthorizedProjectScope,
    require_project_permission,
)

USER_ID = UUID("10000000-0000-4000-8000-000000000001")
WORKSPACE_A = UUID("20000000-0000-4000-8000-000000000001")
WORKSPACE_B = UUID("20000000-0000-4000-8000-000000000002")
PROJECT_A = UUID("30000000-0000-4000-8000-000000000001")
PROJECT_B = UUID("30000000-0000-4000-8000-000000000002")


def test_project_permission_rejects_another_workspace_even_with_known_project_id():
    app = FastAPI()
    principal = AuthenticatedPrincipal(
        user_id=USER_ID,
        memberships=[
            WorkspaceMembership(
                workspace_id=WORKSPACE_A,
                workspace_kind=WorkspaceKind.PERSONAL,
                role=WorkspaceRole.OWNER,
            )
        ],
    )
    app.state.project_workspace_resolver = lambda research_id: {
        PROJECT_A: WORKSPACE_A,
        PROJECT_B: WORKSPACE_B,
    }.get(research_id)

    @app.middleware("http")
    async def attach_trusted_test_principal(request, call_next):
        request.state.authenticated_principal = principal
        return await call_next(request)

    def project_scope(
        research_id: UUID,
        request: Request,
    ) -> AuthorizedProjectScope:
        return require_project_permission(
            request, research_id, WorkspacePermission.READ_PROJECT
        )

    @app.get("/projects/{research_id}")
    def read_project(
        scope: Annotated[AuthorizedProjectScope, Depends(project_scope)],
    ):
        return {"research_id": str(scope.research_id)}

    client = TestClient(app)
    allowed = client.get(f"/projects/{PROJECT_A}")
    denied = client.get(f"/projects/{PROJECT_B}")

    assert allowed.status_code == 200
    assert denied.status_code == 403


def test_project_permission_rejects_mismatched_explicit_workspace_header():
    app = FastAPI()
    principal = AuthenticatedPrincipal(
        user_id=USER_ID,
        memberships=[
            WorkspaceMembership(
                workspace_id=WORKSPACE_A,
                workspace_kind=WorkspaceKind.PERSONAL,
                role=WorkspaceRole.OWNER,
            )
        ],
    )
    app.state.project_workspace_resolver = lambda research_id: WORKSPACE_A

    @app.middleware("http")
    async def attach_trusted_test_principal(request, call_next):
        request.state.authenticated_principal = principal
        return await call_next(request)

    def project_scope(
        research_id: UUID,
        request: Request,
    ) -> AuthorizedProjectScope:
        return require_project_permission(
            request, research_id, WorkspacePermission.READ_PROJECT
        )

    @app.get("/projects/{research_id}")
    def read_project(
        scope: Annotated[AuthorizedProjectScope, Depends(project_scope)],
    ):
        return {"research_id": str(scope.research_id)}

    response = TestClient(app).get(
        f"/projects/{PROJECT_A}",
        headers={"X-Workspace-ID": str(WORKSPACE_B)},
    )

    assert response.status_code == 403
