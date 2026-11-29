export const VOICE_MAX_AUDIO_BYTES = 18 * 1024 * 1024;
export const VOICE_MAX_RECORDING_MS = 3 * 60 * 1000;

const AUDIO_MIME_TYPES = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/ogg;codecs=opus",
  "audio/ogg",
  "audio/mp4",
  "audio/wav",
];

export function selectSupportedAudioMimeType(mediaRecorder) {
  if (!mediaRecorder || typeof mediaRecorder.isTypeSupported !== "function") {
    return undefined;
  }
  for (const mimeType of AUDIO_MIME_TYPES) {
    try {
      if (mediaRecorder.isTypeSupported(mimeType)) return mimeType;
    } catch {
      // Ignore a failed probe and try the next browser-supported format.
    }
  }
  return undefined;
}

export function isMediaRecordingAvailable(mediaRecorder, mediaDevices) {
  return typeof mediaRecorder === "function" &&
    typeof mediaDevices?.getUserMedia === "function";
}

export function getRecordingErrorMessage(errorName) {
  if (errorName === "NotAllowedError" || errorName === "PermissionDeniedError") {
    return "Microphone permission was denied. Allow microphone access in your browser's site settings and try again.";
  }
  if (errorName === "NotFoundError" || errorName === "DevicesNotFoundError") {
    return "No microphone was found. Connect or enable a microphone, then try again.";
  }
  if (errorName === "NotReadableError" || errorName === "TrackStartError") {
    return "The microphone is unavailable or already in use by another application.";
  }
  if (errorName === "SecurityError") {
    return "Microphone access is blocked. Open this app over HTTPS or localhost and check site permissions.";
  }
  if (errorName === "NotSupportedError") {
    return "This browser does not support a compatible audio recording format.";
  }
  return "The browser could not start microphone recording. Check your microphone and site permissions.";
}

export function isValidAudioSize(byteLength, maxBytes = VOICE_MAX_AUDIO_BYTES) {
  return Number.isFinite(byteLength) && byteLength > 0 && byteLength <= maxBytes;
}

export function audioExtensionForMimeType(mimeType) {
  const normalized = (mimeType || "").toLowerCase();
  if (normalized.includes("ogg")) return "ogg";
  if (normalized.includes("mp4") || normalized.includes("m4a")) return "m4a";
  if (normalized.includes("wav")) return "wav";
  return "webm";
}

export function normalizeTranscript(value) {
  return typeof value === "string" ? value.trim() : "";
}

export function isSameConversationScope(expected, current) {
  return Boolean(
    expected &&
      current &&
      expected.researchId &&
      expected.conversationId &&
      expected.researchId === current.researchId &&
      expected.conversationId === current.conversationId
  );
}

export function isVoiceRequestCurrent(expected, current, signal) {
  return !signal?.aborted && isSameConversationScope(expected, current);
}

export function playbackErrorMessage() {
  return "Audio playback failed. Check your browser audio settings and try again.";
}

export function voiceApiErrorMessage(status, detail) {
  const message = typeof detail === "string" && detail.trim()
    ? detail.trim()
    : "The voice request failed.";
  if (status === 503) {
    return "Voice is not configured on the backend. Configure the speech provider to enable recording and spoken replies. Text chat remains available.";
  }
  if (status === 413) {
    return "The recording is too large. Record a shorter clip and try again.";
  }
  if (status === 422) {
    return "The speech provider could not process this recording: " + message;
  }
  if (status === 502) {
    return "The configured speech provider returned an error: " + message;
  }
  return message;
}
