"""Trusted in-process identity adapter for API integration tests only."""

from openresearch.contracts.identity import VerifiedExternalIdentity


def attach_test_identity(app) -> None:
    """Provision a test user and emulate the trusted authentication boundary."""
    if getattr(app.state, "_test_identity_middleware", False):
        return
    user, _workspace = app.state.identity_store.provision_verified_identity(
        VerifiedExternalIdentity(
            issuer="https://test-idp.local/realms/openresearch",
            subject="integration-test-user",
            display_name="Integration Test User",
        )
    )
    principal = app.state.identity_store.load_principal(user.user_id)

    @app.middleware("http")
    async def attach_principal(request, call_next):
        request.state.authenticated_principal = principal
        return await call_next(request)

    app.state._test_identity_middleware = True
