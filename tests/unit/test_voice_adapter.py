"""Tests for the OpenAI-compatible turn-based voice adapter."""

import asyncio

import httpx
import pytest

from openresearch.voice.openai_compatible import (
    OpenAICompatibleVoice,
    VoiceGatewayError,
)


def run(coroutine):
    return asyncio.run(coroutine)


def test_transcribe_sends_audio_and_returns_text() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/audio/transcriptions")
        assert request.headers["authorization"] == "Bearer test-key"
        assert b"recording.wav" in request.content
        return httpx.Response(200, json={"text": "Investigate OSMR in schizophrenia."})

    voice = OpenAICompatibleVoice(
        base_url="https://api.example.test/v1",
        api_key="test-key",
        transport=httpx.MockTransport(handler),
    )
    assert run(voice.transcribe(b"fake wav payload")) == ("Investigate OSMR in schizophrenia.")


def test_synthesize_returns_mp3_bytes() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/audio/speech")
        assert request.headers["authorization"] == "Bearer test-key"
        assert request.content
        return httpx.Response(200, content=b"fake-mp3-audio")

    voice = OpenAICompatibleVoice(
        base_url="https://api.example.test/v1",
        api_key="test-key",
        transport=httpx.MockTransport(handler),
    )
    assert run(voice.synthesize("Here is the research summary.")) == b"fake-mp3-audio"


def test_voice_adapter_enforces_empty_and_large_audio() -> None:
    voice = OpenAICompatibleVoice(base_url="http://localhost:8000/v1", api_key=None)
    with pytest.raises(ValueError, match="empty"):
        run(voice.transcribe(b""))
    with pytest.raises(ValueError, match="20 MB"):
        run(voice.transcribe(b"x" * (20 * 1024 * 1024 + 1)))


def test_voice_adapter_surfaces_provider_failure() -> None:
    voice = OpenAICompatibleVoice(
        base_url="https://api.example.test/v1",
        api_key=None,
        transport=httpx.MockTransport(lambda request: httpx.Response(503)),
    )
    with pytest.raises(VoiceGatewayError, match="HTTP 503"):
        run(voice.synthesize("Speak this response."))


def test_voice_configuration_requires_an_explicit_audio_endpoint(monkeypatch) -> None:
    monkeypatch.delenv("OPENRESEARCH_AUDIO_BASE_URL", raising=False)
    monkeypatch.setenv("OPENRESEARCH_LLM_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setenv("OPENRESEARCH_LLM_API_KEY", "text-only-key")

    assert OpenAICompatibleVoice.from_env() is None

    monkeypatch.setenv("OPENRESEARCH_AUDIO_BASE_URL", "https://audio.example.test/v1")
    voice = OpenAICompatibleVoice.from_env()

    assert voice is not None
