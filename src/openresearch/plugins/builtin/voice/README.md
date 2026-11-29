# Backend voice plugin — integration proposal

**Status: adapter deferred; core registrar contract required.**

The current codebase does not yet provide PluginRegistrar, PluginContext, a plugin registry, or a plugin status endpoint. The plugin package directory currently contains only the general plugins README. Workstream 03 must not invent those shared APIs or register routes directly on FastAPI.

## Existing implementation to reuse

The production speech adapter remains in src/openresearch/voice/openai_compatible.py (OpenAICompatibleVoice). It is already instantiated by the core application and exposed through app.state.voice_service.

The current route contract, which must remain backward-compatible, is:

| Route | Request | Response |
|---|---|---|
| POST /api/v1/voice/transcriptions | Raw audio bytes, Content-Type, X-Audio-Filename | JSON object with a text string |
| POST /api/v1/voice/speech | JSON object with text | MP3 bytes (audio/mpeg) |

The current backend enforces a 20 MB transcription payload limit and an 8,000-character speech input limit. It returns 503 when the voice service is unavailable, 422 for invalid input, and 502 for provider failures.

## Required core integration

Once Workstream 01 publishes the concrete registrar/context contract, implement the adapter against those exact types. The core integration must provide an approved way to access the already configured voice service (or a narrow voice service interface) without exposing raw credentials or mutating the FastAPI application from plugin code.

The adapter should then:
- declare plugin ID openresearch.voice, semantic version and supported plugin API version in the core-approved manifest schema;
- register a health check that reports only configured/unavailable state and safe setup guidance;
- expose namespaced plugin routes if required by the adopted plugin namespace;
- preserve the existing /api/v1/voice/* routes for compatibility, preferably by mounting shared route handlers rather than maintaining two implementations;
- declare voice.transcription and voice.synthesis capabilities plus microphone.capture, conversation.read, conversation.write, and external_service.transmit permissions;
- identify the configured speech provider as an external destination without returning secrets or provider credentials.

Do not add a duplicate speech adapter, copy the existing route business logic, or claim that client-side scope checks replace server-side project authorization. The integration lead should resolve how these legacy singleton speech endpoints gain verified actor and project scope before enabling public multi-user deployments.

## Configuration

The existing environment settings remain authoritative:

- OPENRESEARCH_AUDIO_BASE_URL
- OPENRESEARCH_AUDIO_API_KEY (falls back to OPENRESEARCH_LLM_API_KEY)
- OPENRESEARCH_STT_MODEL
- OPENRESEARCH_TTS_MODEL
- OPENRESEARCH_TTS_VOICE
- OPENRESEARCH_AUDIO_TIMEOUT_SECONDS

Recordings and speech text are transmitted to the configured provider. Do not log audio, transcripts, API keys, or authorization headers.

## Workstream dependency

This directory intentionally contains an adapter proposal only. It must not be treated as a registered or ready plugin until the core framework provides its stable types and the integration lead adds the route/lifecycle hook.