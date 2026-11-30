"""Keycloak OIDC access-token verification for the OpenResearch API.

The API accepts signed bearer access tokens only. It does not trust identity headers,
request bodies, or unsigned JWT claims. Configure a dedicated API audience mapper in
Keycloak so access tokens contain OPENRESEARCH_OIDC_AUDIENCE in the aud claim.
"""

from __future__ import annotations

import os
from typing import Any

import jwt
from jwt import InvalidTokenError, PyJWKClient


class KeycloakConfigurationError(RuntimeError):
    """Raised when the Keycloak OIDC integration is not configured safely."""


class KeycloakAuthenticationError(PermissionError):
    """Raised when a bearer token is missing, invalid, expired, or misdirected."""


class KeycloakOIDCVerifier:
    """Validate Keycloak RS256 access tokens against the realm JWKS and claims."""

    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        authorized_party: str | None = None,
        jwks_url: str | None = None,
    ) -> None:
        self.issuer = issuer.rstrip("/")
        self.audience = audience
        self.authorized_party = authorized_party
        self.jwks_url = jwks_url or f"{self.issuer}/protocol/openid-connect/certs"
        if not self.issuer.startswith("https://") and not self.issuer.startswith(
            "http://localhost"
        ):
            raise KeycloakConfigurationError("Keycloak issuer must use HTTPS outside localhost.")
        if not self.audience.strip():
            raise KeycloakConfigurationError("An explicit OIDC API audience is required.")
        self._jwks = PyJWKClient(self.jwks_url, cache_keys=True, lifespan=300)

    @classmethod
    def from_env(cls) -> KeycloakOIDCVerifier | None:
        issuer = os.getenv("OPENRESEARCH_OIDC_ISSUER", "").strip()
        audience = os.getenv("OPENRESEARCH_OIDC_AUDIENCE", "").strip()
        if not issuer and not audience:
            return None
        if not issuer or not audience:
            raise KeycloakConfigurationError(
                "Set both OPENRESEARCH_OIDC_ISSUER and OPENRESEARCH_OIDC_AUDIENCE."
            )
        return cls(
            issuer=issuer,
            audience=audience,
            authorized_party=os.getenv("OPENRESEARCH_OIDC_CLIENT_ID", "").strip() or None,
            jwks_url=os.getenv("OPENRESEARCH_OIDC_JWKS_URL", "").strip() or None,
        )

    def verify_access_token(self, token: str) -> dict[str, Any]:
        """Return claims only after signature, issuer, audience and time validation."""
        try:
            signing_key = self._jwks.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self.audience,
                issuer=self.issuer,
                options={"require": ["exp", "iat", "sub", "iss", "aud"]},
                leeway=30,
            )
        except (InvalidTokenError, jwt.PyJWKClientError, ValueError) as exc:
            raise KeycloakAuthenticationError("Invalid Keycloak access token.") from exc
        if not isinstance(claims.get("sub"), str) or not claims["sub"].strip():
            raise KeycloakAuthenticationError("Keycloak token has no subject.")
        if self.authorized_party and claims.get("azp") != self.authorized_party:
            raise KeycloakAuthenticationError("Keycloak token was issued to an unexpected client.")
        return claims
