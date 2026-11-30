"""SQLite persistence for users, personal workspaces, and organisations.

This store is an account/workspace foundation for local development. It does not
authenticate users. Only call `provision_verified_identity` with identity claims
that have already been validated by a trusted authentication adapter.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from openresearch.contracts.identity import (
    AuthenticatedPrincipal,
    OrganizationCreateRequest,
    UserRecord,
    VerifiedExternalIdentity,
    WorkspaceMembership,
    WorkspaceMembershipRecord,
    WorkspaceRecord,
)


class IdentityNotFoundError(LookupError):
    """Raised when an account does not exist."""


class IdentityConflictError(ValueError):
    """Raised when a workspace or membership conflicts with persisted state."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


class SQLiteIdentityStore:
    """Persist external identities and workspace membership for local development.

    The external identity subject is unique per issuer. Personal workspace
    provisioning is idempotent. Organisation creation and owner membership happen
    in one transaction.

    This is not a production authentication provider or a multi-tenant replacement
    for the existing research stores. Research data stores remain single-user until
    each resource family is migrated to workspace-scoped access.
    """

    def __init__(self, database_path: str | Path = "data/openresearch.sqlite3") -> None:
        self._database_path = str(database_path)
        if self._database_path != ":memory:":
            Path(self._database_path).expanduser().resolve().parent.mkdir(
                parents=True, exist_ok=True
            )
        self._initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self._database_path, timeout=15.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS identity_users (
                    user_id TEXT PRIMARY KEY,
                    issuer TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    display_name TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(issuer, subject)
                );

                CREATE TABLE IF NOT EXISTS workspaces (
                    workspace_id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL CHECK (kind IN ('personal', 'organization')),
                    name TEXT NOT NULL,
                    created_by TEXT NOT NULL REFERENCES identity_users(user_id),
                    personal_owner_user_id TEXT UNIQUE REFERENCES identity_users(user_id),
                    created_at TEXT NOT NULL,
                    CHECK (
                        (kind = 'personal' AND personal_owner_user_id IS NOT NULL)
                        OR (kind = 'organization' AND personal_owner_user_id IS NULL)
                    )
                );

                CREATE TABLE IF NOT EXISTS workspace_memberships (
                    membership_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id),
                    user_id TEXT NOT NULL REFERENCES identity_users(user_id),
                    role TEXT NOT NULL CHECK (
                        role IN ('owner', 'admin', 'researcher', 'viewer')
                    ),
                    status TEXT NOT NULL CHECK (
                        status IN ('active', 'invited', 'suspended')
                    ),
                    created_at TEXT NOT NULL,
                    UNIQUE(workspace_id, user_id)
                );

                CREATE INDEX IF NOT EXISTS idx_workspace_memberships_user
                    ON workspace_memberships(user_id, status);
                CREATE INDEX IF NOT EXISTS idx_workspace_memberships_workspace
                    ON workspace_memberships(workspace_id, status);

                CREATE TABLE IF NOT EXISTS research_project_workspaces (
                    research_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id),
                    created_by TEXT NOT NULL REFERENCES identity_users(user_id),
                    created_at TEXT NOT NULL
                );
                """
            )

    @staticmethod
    def _user_from_row(row: sqlite3.Row) -> UserRecord:
        return UserRecord.model_validate(
            {
                "user_id": row["user_id"],
                "issuer": row["issuer"],
                "subject": row["subject"],
                "display_name": row["display_name"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
        )

    @staticmethod
    def _workspace_from_row(row: sqlite3.Row) -> WorkspaceRecord:
        return WorkspaceRecord.model_validate(
            {
                "workspace_id": row["workspace_id"],
                "kind": row["kind"],
                "name": row["name"],
                "created_by": row["created_by"],
                "created_at": row["created_at"],
            }
        )

    @staticmethod
    def _membership_from_row(row: sqlite3.Row) -> WorkspaceMembershipRecord:
        return WorkspaceMembershipRecord.model_validate(
            {
                "membership_id": row["membership_id"],
                "workspace_id": row["workspace_id"],
                "user_id": row["user_id"],
                "role": row["role"],
                "status": row["status"],
                "created_at": row["created_at"],
            }
        )

    def provision_verified_identity(
        self,
        identity: VerifiedExternalIdentity,
    ) -> tuple[UserRecord, WorkspaceRecord]:
        """Provision an identity only after a trusted external adapter verifies it."""
        return self._provision_identity(
            issuer=str(identity.issuer),
            subject=identity.subject,
            display_name=identity.display_name,
        )

    def provision_local_development_identity(
        self,
        *,
        subject: str,
        display_name: str = "Local development",
    ) -> tuple[UserRecord, WorkspaceRecord]:
        """Provision the configured local identity; never derive it from a request."""
        if not subject.strip() or len(subject) > 255:
            raise ValueError("Local development subject must contain 1 to 255 characters.")
        return self._provision_identity(
            issuer="http://localhost/openresearch-local-development",
            subject=subject.strip(),
            display_name=display_name.strip()[:200] or "Local development",
        )

    def _provision_identity(
        self,
        *,
        issuer: str,
        subject: str,
        display_name: str | None,
    ) -> tuple[UserRecord, WorkspaceRecord]:
        """Create/update a user and ensure their personal workspace exists.

        Call only after an authentication adapter validates the external identity.
        Repeated calls for the same issuer/subject return the same user and
        personal workspace.
        """
        now = _utc_now()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM identity_users WHERE issuer = ? AND subject = ?",
                (issuer, subject),
            ).fetchone()

            if row is None:
                user_id = uuid4()
                connection.execute(
                    """
                    INSERT INTO identity_users (
                        user_id, issuer, subject, display_name, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(user_id),
                        issuer,
                        subject,
                        display_name,
                        now.isoformat(),
                        now.isoformat(),
                    ),
                )
            else:
                user_id = UUID(row["user_id"])
                connection.execute(
                    """
                    UPDATE identity_users SET display_name = ?, updated_at = ?
                    WHERE user_id = ?
                    """,
                    (display_name, now.isoformat(), str(user_id)),
                )

            workspace_row = connection.execute(
                """
                SELECT * FROM workspaces
                WHERE kind = 'personal' AND personal_owner_user_id = ?
                """,
                (str(user_id),),
            ).fetchone()
            if workspace_row is None:
                workspace_id = uuid4()
                workspace_name = (
                    f"{display_name}'s workspace"
                    if display_name
                    else "Personal workspace"
                )
                connection.execute(
                    """
                    INSERT INTO workspaces (
                        workspace_id, kind, name, created_by,
                        personal_owner_user_id, created_at
                    ) VALUES (?, 'personal', ?, ?, ?, ?)
                    """,
                    (
                        str(workspace_id),
                        workspace_name,
                        str(user_id),
                        str(user_id),
                        now.isoformat(),
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO workspace_memberships (
                        membership_id, workspace_id, user_id, role, status, created_at
                    ) VALUES (?, ?, ?, 'owner', 'active', ?)
                    """,
                    (str(uuid4()), str(workspace_id), str(user_id), now.isoformat()),
                )
                workspace_row = connection.execute(
                    "SELECT * FROM workspaces WHERE workspace_id = ?",
                    (str(workspace_id),),
                ).fetchone()
            else:
                owner_membership = connection.execute(
                    """
                    SELECT 1 FROM workspace_memberships
                    WHERE workspace_id = ? AND user_id = ?
                      AND role = 'owner' AND status = 'active'
                    """,
                    (workspace_row["workspace_id"], str(user_id)),
                ).fetchone()
                if owner_membership is None:
                    raise IdentityConflictError(
                        "Personal workspace is missing its active owner membership"
                    )

            user_row = connection.execute(
                "SELECT * FROM identity_users WHERE user_id = ?",
                (str(user_id),),
            ).fetchone()
            return self._user_from_row(user_row), self._workspace_from_row(workspace_row)

    def create_organization(
        self,
        owner_user_id: UUID,
        request: OrganizationCreateRequest,
    ) -> WorkspaceRecord:
        """Create an organisation workspace and its owner membership atomically."""
        now = _utc_now()
        workspace_id = uuid4()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            owner = connection.execute(
                "SELECT 1 FROM identity_users WHERE user_id = ?",
                (str(owner_user_id),),
            ).fetchone()
            if owner is None:
                raise IdentityNotFoundError(f"User {owner_user_id} does not exist")

            connection.execute(
                """
                INSERT INTO workspaces (
                    workspace_id, kind, name, created_by,
                    personal_owner_user_id, created_at
                ) VALUES (?, 'organization', ?, ?, NULL, ?)
                """,
                (
                    str(workspace_id),
                    request.name,
                    str(owner_user_id),
                    now.isoformat(),
                ),
            )
            connection.execute(
                """
                INSERT INTO workspace_memberships (
                    membership_id, workspace_id, user_id, role, status, created_at
                ) VALUES (?, ?, ?, 'owner', 'active', ?)
                """,
                (str(uuid4()), str(workspace_id), str(owner_user_id), now.isoformat()),
            )
            row = connection.execute(
                "SELECT * FROM workspaces WHERE workspace_id = ?",
                (str(workspace_id),),
            ).fetchone()
        return self._workspace_from_row(row)

    def list_memberships(self, user_id: UUID) -> list[WorkspaceMembershipRecord]:
        """List persisted workspace memberships for an existing user."""
        with self._connect() as connection:
            user = connection.execute(
                "SELECT 1 FROM identity_users WHERE user_id = ?",
                (str(user_id),),
            ).fetchone()
            if user is None:
                raise IdentityNotFoundError(f"User {user_id} does not exist")
            rows = connection.execute(
                """
                SELECT * FROM workspace_memberships
                WHERE user_id = ? ORDER BY created_at, workspace_id
                """,
                (str(user_id),),
            ).fetchall()
        return [self._membership_from_row(row) for row in rows]

    def load_principal(self, user_id: UUID) -> AuthenticatedPrincipal:
        """Build an internal authorization principal for a previously authenticated user.

        The caller must derive user_id from a verified authentication session, never
        from a request body, query parameter, or arbitrary client-supplied header.
        """
        with self._connect() as connection:
            user = connection.execute(
                "SELECT 1 FROM identity_users WHERE user_id = ?",
                (str(user_id),),
            ).fetchone()
            if user is None:
                raise IdentityNotFoundError(f"User {user_id} does not exist")
            rows = connection.execute(
                """
                SELECT m.workspace_id, w.kind, m.role, m.status
                FROM workspace_memberships AS m
                JOIN workspaces AS w ON w.workspace_id = m.workspace_id
                WHERE m.user_id = ?
                ORDER BY m.created_at, m.workspace_id
                """,
                (str(user_id),),
            ).fetchall()
        memberships = [
            WorkspaceMembership(
                workspace_id=row["workspace_id"],
                workspace_kind=row["kind"],
                role=row["role"],
                status=row["status"],
            )
            for row in rows
        ]
        return AuthenticatedPrincipal(user_id=user_id, memberships=memberships)

    def assign_project_workspace(
        self,
        research_id: UUID,
        workspace_id: UUID,
        user_id: UUID,
    ) -> None:
        """Bind a newly created research case to one authorized workspace, once."""
        now = _utc_now().isoformat()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            membership = connection.execute(
                """
                SELECT 1 FROM workspace_memberships
                WHERE workspace_id = ? AND user_id = ? AND status = 'active'
                """,
                (str(workspace_id), str(user_id)),
            ).fetchone()
            if membership is None:
                raise IdentityConflictError("An active workspace membership is required.")
            existing = connection.execute(
                "SELECT workspace_id FROM research_project_workspaces WHERE research_id = ?",
                (str(research_id),),
            ).fetchone()
            if existing is not None:
                if existing["workspace_id"] != str(workspace_id):
                    raise IdentityConflictError("Research project ownership cannot be reassigned.")
                return
            connection.execute(
                """
                INSERT INTO research_project_workspaces (
                    research_id, workspace_id, created_by, created_at
                ) VALUES (?, ?, ?, ?)
                """,
                (str(research_id), str(workspace_id), str(user_id), now),
            )

    def resolve_project_workspace(self, research_id: UUID) -> UUID | None:
        """Resolve only explicitly mapped research projects; legacy unmapped projects deny."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT workspace_id FROM research_project_workspaces WHERE research_id = ?",
                (str(research_id),),
            ).fetchone()
        return UUID(row["workspace_id"]) if row is not None else None
