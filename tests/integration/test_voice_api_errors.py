"""API error-path tests for configured voice services."""

import asyncio

import httpx

from openresearch.api.app import create_app
from openresearch.voice.openai_compatible import VoiceGatewayError


class FailedVoiceService:
    async def transcribe(self, audio: bytes, *, filename: str, content_type: str):
        raise VoiceGatewayError("transcription provider unavailable")

    async def synthesize(self, text: str):
        raise VoiceGatewayError("speech provider unavailable")


def request_api(app, method: str, path: str, payload: dict | None = None):
    async def send():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://openresearch.test",
        ) as client:
            return await client.request(method, path, json=payload)

    return asyncio.run(send())


def test_voice_speech_surfaces_upstream_failure_as_gateway_error(tmp_path):
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "voice-error.sqlite3",
        voice_service=FailedVoiceService(),
    )

    response = request_api(
        app,
        "POST",
        "/api/v1/voice/speech",
        {"text": "Speak the research update."},
    )

    assert response.status_code == 502
    assert "speech provider unavailable" in response.json()["detail"]


def test_voice_speech_rejects_empty_text_before_provider_call(tmp_path):
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "voice-invalid.sqlite3",
        voice_service=FailedVoiceService(),
    )

    response = request_api(
        app,
        "POST",
        "/api/v1/voice/speech",
        {"text": ""},
    )

    assert response.status_code == 422
