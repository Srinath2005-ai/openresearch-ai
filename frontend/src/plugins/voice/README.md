# Voice frontend plugin

This folder is a self-contained React contribution for turn-based voice input and assistant speech output. It deliberately does not edit the shared API client, application shell, global styles, or shared plugin contracts.

## Integration contract

The core host must render **VoiceComposer** in the approved **chat.composer.actions** slot and provide:

- **researchId**: the active research project's ID.
- **conversationId**: the conversation ID already selected by the core host for that research project.
- **voiceConfigured**: true when health.voice_configured is true.
- **conversationReady**: whether the existing conversation model is configured.
- **disabled**: true while the core chat composer is sending or switching conversations.
- **onConversationUpdated(conversationId)**: the host's existing message-history refresh callback.

A typical host integration is:

    <VoiceComposer
      researchId={activeResearchId}
      conversationId={activeConversationId}
      voiceConfigured={health?.voice_configured === true}
      conversationReady={health?.llm_configured === true}
      disabled={isSending || loadingMessages}
      onConversationUpdated={refreshMessages}
    />

For the **message.actions** slot, render **VoiceMessageAction** for an assistant message and pass both its immutable messageScope and the currently active activeScope. The action intentionally hides itself when these scopes differ.

The plugin shell and registry are owned by Workstream 02 and are not present on this branch yet. The integration lead must add the static import/catalog entry and slot registration; this module does not create its own active project state.

## Existing backend contract

- **POST /api/v1/voice/transcriptions**: raw audio request body; Content-Type describes the MediaRecorder blob; X-Audio-Filename identifies a safe extension; response object contains a text string.
- **POST /api/v1/voice/speech**: JSON body containing text; response is audio/mpeg.
- **POST /api/v1/conversations/{conversation_id}/messages/stream**: JSON body containing content and modality=voice_transcription; standard token/error/done SSE events.
- **GET /api/v1/conversations?limit=200**: used as a fail-closed client guard to verify that the supplied conversation belongs to the supplied research project before sending a transcript.

The transcription upload is capped at 18 MB in the UI (below the backend's 20 MB hard limit), and browser recording is capped at 3 minutes. The backend remains authoritative.

## Privacy and scope

Audio is held in browser memory and is not written to local storage or an application artifact. It is sent to the speech provider configured by the backend only after the researcher explicitly selects Transcribe. The editable transcript is sent to the selected project's existing conversation. Request controllers are aborted and local recording/playback resources are released when the active project or conversation changes or the component unmounts.

This is a client-side project/conversation consistency guard, not multi-tenant authorization. The current prototype does not yet enforce authenticated object-level project access on these legacy endpoints; deployment must remain local/trusted until the core authentication and server-side authorization workstream closes that gap.

## Checks and manual browser coverage

Run the dependency-free helper tests:

    cd frontend
    node --test src/plugins/voice/tests/voiceUtils.test.mjs

Run the frontend static checks:

    npm run typecheck
    npm run build

Browser acceptance checks still required during integration:
1. Deny microphone permission; verify the error is actionable and ordinary text chat remains usable.
2. Use a browser without MediaRecorder or with no supported format; verify voice fails closed without breaking the page.
3. Record an empty clip if the browser permits it; verify it cannot be transcribed.
4. Preview, retake, record again, and transcribe; verify transcript editing changes the submitted text.
5. Simulate transcription/send 503, provider 502, network failure, cancellation, and component unmount.
6. Switch project or conversation while transcription, streaming, or speech is pending; verify stale tokens/audio do not appear in the new scope.
7. Block browser audio playback; verify a recoverable playback error and that Stop/Replay behave correctly.

The existing frontend package does not include a React DOM test runner, browser automation, or a microphone mock. Node tests cover pure browser/API guard helpers; the remaining acceptance checks require the integration browser test environment.
