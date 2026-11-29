"""Negative tests for missing API authentication and resource authorization.

These tests intentionally fail against the current prototype until verified identity
and object-level workspace authorization are wired into the FastAPI boundary.
"""

import asyncio

import httpx
import pytest

from openresearch.api.app import create_app


class ConfiguredVoiceService:
    async def transcribe(self, audio: bytes, *, filename: str, content_type: str):
        return "Transcribed private research audio."

    async def synthesize(self, text: str):
        return b"fake-mp3"


def request_api(app, method: str, path: str, payload: dict | None = None):
    async def send():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://openresearch.test",
        ) as client:
            return await client.request(method, path, json=payload)

    return asyncio.run(send())


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("GET", "/api/v1/research/cases?limit=100", None),
        ("GET", "/api/v1/conversations?limit=200", None),
        ("GET", "/api/v1/research/runs?limit=100", None),
        ("POST", "/api/v1/conversations", {"title": "Unauthenticated conversation"}),
    ],
)
def test_project_resources_reject_requests_without_verified_identity(
    tmp_path, method, path, payload
):
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "unauthenticated-api.sqlite3",
    )

    response = request_api(app, method, path, payload)

    assert response.status_code in {401, 403}, (
        f"{method} {path} exposed or mutated project resources without a verified principal "
        f"(HTTP {response.status_code})"
    )


def test_voice_provider_requires_an_authenticated_permission_context(tmp_path):
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "unauthenticated-voice.sqlite3",
        voice_service=ConfiguredVoiceService(),
    )

    response = request_api(
        app,
        "POST",
        "/api/v1/voice/speech",
        {"text": "Speak a private research summary."},
    )

    assert response.status_code in {401, 403}, (
        "The configured speech provider was callable without an authenticated principal "
        f"or voice permission (HTTP {response.status_code})"
    )
