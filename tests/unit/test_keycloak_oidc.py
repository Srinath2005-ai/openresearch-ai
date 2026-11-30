from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from openresearch.security.keycloak import (
    KeycloakAuthenticationError,
    KeycloakConfigurationError,
    KeycloakOIDCVerifier,
)


class FakeJwks:
    def __init__(self, key):
        self.key = key

    def get_signing_key_from_jwt(self, _token):
        return SimpleNamespace(key=self.key)


@pytest.fixture
def verifier_and_key():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    verifier = KeycloakOIDCVerifier(
        issuer="https://sso.example.test/realms/openresearch",
        audience="openresearch-api",
        authorized_party="openresearch-web",
    )
    verifier._jwks = FakeJwks(private_key.public_key())
    return verifier, private_key


def make_token(private_key, **overrides):
    now = datetime.now(UTC)
    claims = {
        "iss": "https://sso.example.test/realms/openresearch",
        "sub": "keycloak-subject-123",
        "aud": "openresearch-api",
        "azp": "openresearch-web",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }
    claims.update(overrides)
    return jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": "test-key"})


def test_keycloak_verifier_accepts_valid_signed_access_token(verifier_and_key):
    verifier, private_key = verifier_and_key
    claims = verifier.verify_access_token(make_token(private_key))
    assert claims["sub"] == "keycloak-subject-123"
    assert claims["aud"] == "openresearch-api"


def test_keycloak_verifier_rejects_wrong_issuer(verifier_and_key):
    verifier, private_key = verifier_and_key
    token = make_token(private_key, iss="https://attacker.test/realms/other")
    with pytest.raises(KeycloakAuthenticationError):
        verifier.verify_access_token(token)


def test_keycloak_verifier_rejects_wrong_audience(verifier_and_key):
    verifier, private_key = verifier_and_key
    token = make_token(private_key, aud="another-api")
    with pytest.raises(KeycloakAuthenticationError):
        verifier.verify_access_token(token)


def test_keycloak_verifier_rejects_unexpected_authorized_party(verifier_and_key):
    verifier, private_key = verifier_and_key
    token = make_token(private_key, azp="untrusted-client")
    with pytest.raises(KeycloakAuthenticationError):
        verifier.verify_access_token(token)


def test_keycloak_verifier_rejects_expired_token(verifier_and_key):
    verifier, private_key = verifier_and_key
    expired = datetime.now(UTC) - timedelta(minutes=2)
    token = make_token(private_key, exp=expired)
    with pytest.raises(KeycloakAuthenticationError):
        verifier.verify_access_token(token)


def test_keycloak_environment_requires_issuer_and_audience(monkeypatch):
    monkeypatch.setenv("OPENRESEARCH_OIDC_ISSUER", "https://sso.example.test/realms/openresearch")
    monkeypatch.delenv("OPENRESEARCH_OIDC_AUDIENCE", raising=False)
    with pytest.raises(KeycloakConfigurationError):
        KeycloakOIDCVerifier.from_env()
