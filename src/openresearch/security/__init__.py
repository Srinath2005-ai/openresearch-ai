"""Security policies for identity, workspace access, and supervised execution."""

from openresearch.security.authorization import (
    AuthorizationError,
    require_workspace_permission,
)

__all__ = ["AuthorizationError", "require_workspace_permission"]
