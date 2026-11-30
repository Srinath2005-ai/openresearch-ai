"""Fail-closed authorization dependency for plugin API surfaces.

Replace this adapter only when the core OIDC identity and object-level project
authorization service is available. An empty dependency list is never a safe default.
"""
from fastapi import HTTPException, Request


async def require_authenticated_project_scope(request: Request) -> None:
    """Reject plugin access until the core can verify actor and project membership."""
    del request
    raise HTTPException(
        status_code=503,
        detail=(
            "Plugin APIs are disabled until authenticated identity and "
            "object-level project/workspace authorization are configured."
        ),
    )
