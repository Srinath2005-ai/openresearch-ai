import assert from "node:assert/strict";
import test from "node:test";
import {
  VOICE_MAX_AUDIO_BYTES,
  audioExtensionForMimeType,
  getRecordingErrorMessage,
  isMediaRecordingAvailable,
  isSameConversationScope,
  isValidAudioSize,
  isVoiceRequestCurrent,
  normalizeTranscript,
  playbackErrorMessage,
  selectSupportedAudioMimeType,
  voiceApiErrorMessage,
} from "../voiceUtils.mjs";

test("selects the first browser-supported recording format", () => {
  const recorder = {
    isTypeSupported: (mimeType) => mimeType === "audio/ogg;codecs=opus",
  };
  assert.equal(selectSupportedAudioMimeType(recorder), "audio/ogg;codecs=opus");
});

test("returns undefined when no probed format is supported", () => {
  assert.equal(selectSupportedAudioMimeType({ isTypeSupported: () => false }), undefined);
});

test("detects missing MediaRecorder and microphone APIs", () => {
  assert.equal(isMediaRecordingAvailable(undefined, { getUserMedia() {} }), false);
  assert.equal(isMediaRecordingAvailable(function MediaRecorderMock() {}, null), false);
  assert.equal(
    isMediaRecordingAvailable(function MediaRecorderMock() {}, { getUserMedia() {} }),
    true,
  );
});

test("maps microphone permission and unsupported-format failures", () => {
  assert.match(getRecordingErrorMessage("NotAllowedError"), /permission was denied/i);
  assert.match(getRecordingErrorMessage("NotFoundError"), /No microphone/i);
  assert.match(getRecordingErrorMessage("NotSupportedError"), /recording format/i);
});

test("rejects empty and over-limit audio while allowing a bounded clip", () => {
  assert.equal(isValidAudioSize(0), false);
  assert.equal(isValidAudioSize(512), true);
  assert.equal(isValidAudioSize(VOICE_MAX_AUDIO_BYTES + 1), false);
});

test("uses an upload extension derived from the recording MIME type", () => {
  assert.equal(audioExtensionForMimeType("audio/ogg;codecs=opus"), "ogg");
  assert.equal(audioExtensionForMimeType("audio/mp4"), "m4a");
  assert.equal(audioExtensionForMimeType("audio/webm"), "webm");
});

test("normalizes the edited transcript that is sent to conversation", () => {
  assert.equal(normalizeTranscript("  corrected user transcript  "), "corrected user transcript");
  assert.equal(normalizeTranscript("   "), "");
  assert.equal(normalizeTranscript(null), "");
});

test("requires both active project and conversation to match", () => {
  const scope = { researchId: "project-a", conversationId: "conversation-a" };
  assert.equal(isSameConversationScope(scope, scope), true);
  assert.equal(
    isSameConversationScope(scope, { researchId: "project-b", conversationId: "conversation-a" }),
    false,
  );
  assert.equal(
    isSameConversationScope(scope, { researchId: "project-a", conversationId: "conversation-b" }),
    false,
  );
  assert.equal(isSameConversationScope(scope, null), false);
});

test("does not accept an aborted or cross-scope voice request", () => {
  const scope = { researchId: "project-a", conversationId: "conversation-a" };
  const controller = new AbortController();
  assert.equal(isVoiceRequestCurrent(scope, scope, controller.signal), true);
  controller.abort();
  assert.equal(isVoiceRequestCurrent(scope, scope, controller.signal), false);
  assert.equal(
    isVoiceRequestCurrent(scope, { researchId: "project-b", conversationId: "conversation-a" }, new AbortController().signal),
    false,
  );
});

test("maps browser playback failure to an actionable message", () => {
  assert.match(playbackErrorMessage(), /playback failed/i);
});

test("explains voice 503 without implying chat is disabled", () => {
  const message = voiceApiErrorMessage(503, "No speech provider.");
  assert.match(message, /not configured/i);
  assert.match(message, /Text chat remains available/i);
});

test("maps provider and upload-limit API failures", () => {
  assert.match(voiceApiErrorMessage(413, "large"), /too large/i);
  assert.match(voiceApiErrorMessage(502, "provider down"), /speech provider returned an error/i);
});
