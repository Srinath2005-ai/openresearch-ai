"""OpenAI-compatible speech-to-text and text-to-speech adapter."""

from __future__ import annotations

import os

import httpx


class VoiceConfigurationError(ValueError):
    """Raised when voice-provider configuration is incomplete or invalid."""


class VoiceGatewayError(RuntimeError):
    """Raised when a speech provider request fails."""


class OpenAICompatibleVoice:
    """Speech adapter using /audio/transcriptions and /audio/speech endpoints."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str | None,
        transcription_model: str = "whisper-1",
        speech_model: str = "tts-1",
        voice: str = "alloy",
        timeout_seconds: float = 90.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        normalized_url = base_url.strip().rstrip("/")
        if not normalized_url.startswith(("http://", "https://")):
            raise VoiceConfigurationError("Voice base_url must be an http:// or https:// URL")
        if timeout_seconds <= 0:
            raise VoiceConfigurationError("Voice timeout must be positive")
        if not transcription_model.strip() or not speech_model.strip():
            raise VoiceConfigurationError("Voice model names must not be empty")
        self._base_url = normalized_url
        self._api_key = api_key.strip() if api_key and api_key.strip() else None
        self._transcription_model = transcription_model.strip()
        self._speech_model = speech_model.strip()
        self._voice = voice.strip() or "alloy"
        self._timeout_seconds = timeout_seconds
        self._transport = transport

    @classmethod
    def from_env(cls) -> OpenAICompatibleVoice | None:
        base_url = os.getenv(
            "OPENRESEARCH_AUDIO_BASE_URL",
            os.getenv("OPENRESEARCH_LLM_BASE_URL", ""),
        ).strip()
        if not base_url:
            return None
        return cls(
            base_url=base_url,
            api_key=os.getenv(
                "OPENRESEARCH_AUDIO_API_KEY",
                os.getenv("OPENRESEARCH_LLM_API_KEY"),
            ),
            transcription_model=os.getenv("OPENRESEARCH_STT_MODEL", "whisper-1"),
            speech_model=os.getenv("OPENRESEARCH_TTS_MODEL", "tts-1"),
            voice=os.getenv("OPENRESEARCH_TTS_VOICE", "alloy"),
            timeout_seconds=float(os.getenv("OPENRESEARCH_AUDIO_TIMEOUT_SECONDS", "90")),
        )

    def _headers(self) -> dict[str, str]:
        headers = {}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    async def transcribe(
        self,
        audio: bytes,
        *,
        filename: str = "recording.wav",
        content_type: str = "audio/wav",
    ) -> str:
        """Transcribe one bounded audio upload using the configured speech model."""
        if not audio:
            raise ValueError("Audio upload is empty")
        if len(audio) > 20 * 1024 * 1024:
            raise ValueError("Audio upload exceeds the 20 MB limit")
        safe_name = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1][:120] or "recording.wav"
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(
                    f"{self._base_url}/audio/transcriptions",
                    headers=self._headers(),
                    data={"model": self._transcription_model, "response_format": "json"},
                    files={"file": (safe_name, audio, content_type)},
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.TimeoutException as exc:
            raise VoiceGatewayError("Speech transcription timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise VoiceGatewayError(
                f"Speech transcription provider returned HTTP {exc.response.status_code}"
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise VoiceGatewayError(
                "Could not communicate with the speech transcription provider"
            ) from exc
        text = payload.get("text") if isinstance(payload, dict) else None
        if not isinstance(text, str) or not text.strip():
            raise VoiceGatewayError("Speech provider returned no transcription text")
        return text.strip()

    async def synthesize(self, text: str) -> bytes:
        """Generate MP3 speech for one assistant response."""
        normalized = text.strip()
        if not normalized:
            raise ValueError("Text to synthesize must not be empty")
        if len(normalized) > 8_000:
            raise ValueError("Text to synthesize exceeds the 8000-character limit")
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(
                    f"{self._base_url}/audio/speech",
                    headers={**self._headers(), "Content-Type": "application/json"},
                    json={
                        "model": self._speech_model,
                        "voice": self._voice,
                        "input": normalized,
                        "response_format": "mp3",
                    },
                )
                response.raise_for_status()
                audio = response.content
        except httpx.TimeoutException as exc:
            raise VoiceGatewayError("Speech synthesis timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise VoiceGatewayError(
                f"Speech synthesis provider returned HTTP {exc.response.status_code}"
            ) from exc
        except httpx.HTTPError as exc:
            raise VoiceGatewayError(
                "Could not communicate with the speech synthesis provider"
            ) from exc
        if not audio:
            raise VoiceGatewayError("Speech provider returned an empty audio response")
        return audio
