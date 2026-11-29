"""Typed identity, workspace, and membership contracts.

AuthenticatedPrincipal must be created from a verified authentication context.
Never construct it directly from untrusted request-body fields or arbitrary headers.
"""

from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class WorkspaceKind(str, Enum):
    """Workspace ownership model."""

    PERSONAL = "personal"
    ORGANIZATION = "organization"


class WorkspaceRole(str, Enum):
    """Initial workspace-level roles."""

    OWNER = "owner"
    ADMIN = "admin"
    RESEARCHER = "researcher"
    VIEWER = "viewer"


class MembershipStatus(str, Enum):
    """Workspace membership lifecycle."""

    ACTIVE = "active"
    INVITED = "invited"
    SUSPENDED = "suspended"


class WorkspacePermission(str, Enum):
    """Backend operations protected by workspace authorization."""

    READ_WORKSPACE = "read_workspace"
    MANAGE_MEMBERS = "manage_members"
    MANAGE_WORKSPACE_SETTINGS = "manage_workspace_settings"
    CREATE_PROJECT = "create_project"
    READ_PROJECT = "read_project"
    EDIT_PROJECT = "edit_project"
    CREATE_RESEARCH_RUN = "create_research_run"
    EXECUTE_RESEARCH_RUN = "execute_research_run"
    DECIDE_APPROVAL = "decide_approval"
    READ_ARTIFACT = "read_artifact"
    DELETE_ARTIFACT = "delete_artifact"


class WorkspaceMembership(BaseModel):
    """A user's role and status in one personal or organisation workspace."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: UUID
    workspace_kind: WorkspaceKind
    role: WorkspaceRole
    status: MembershipStatus = MembershipStatus.ACTIVE


class AuthenticatedPrincipal(BaseModel):
    """Verified user identity and the workspace memberships loaded for that user.

    This model is an internal authorization input. Authentication middleware or a
    trusted identity provider integration must establish the user identity first.
    """

    model_config = ConfigDict(extra="forbid")

    user_id: UUID
    memberships: list[WorkspaceMembership] = Field(default_factory=list)

    @model_validator(mode="after")
    def ensure_unique_workspace_memberships(self) -> "AuthenticatedPrincipal":
        workspace_ids = [membership.workspace_id for membership in self.memberships]
        if len(workspace_ids) != len(set(workspace_ids)):
            raise ValueError("A principal cannot have duplicate memberships for one workspace")
        return self
