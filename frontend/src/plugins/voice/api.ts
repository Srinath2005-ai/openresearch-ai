import type { VoiceScope } from "./types";
import {
  audioExtensionForMimeType,
  isSameConversationScope,
  isValidAudioSize,
  normalizeTranscript,
  voiceApiErrorMessage,
} from "./voiceUtils.mjs";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
function apiUrl(path: string): string {
  return API_BASE_URL + path;
}

export class VoiceApiError extends Error {
  readonly status: number | null;
  constructor(message: string, status: number | null = null) {
    super(message);
    this.name = "VoiceApiError";
    this.status = status;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

async function responseError(response: Response): Promise<VoiceApiError> {
  let detail: unknown = null;
  try {
    const body: unknown = await response.json();
    if (isRecord(body) && "detail" in body) detail = body.detail;
  } catch {
    // Non-JSON gateway and proxy error bodies are intentionally not echoed.
  }
  return new VoiceApiError(voiceApiErrorMessage(response.status, detail), response.status);
}

export async function assertConversationScope(
  scope: VoiceScope,
  signal: AbortSignal,
): Promise<void> {
  const response = await fetch(apiUrl("/api/v1/conversations?limit=200"), {
    credentials: "same-origin",
    cache: "no-store",
    signal,
  });
  if (!response.ok) throw await responseError(response);
  const payload: unknown = await response.json();
  if (!Array.isArray(payload)) {
    throw new VoiceApiError("The API returned an invalid conversation list.");
  }

  const matchingConversation = payload.find(
    (item: unknown) => isRecord(item) && item.conversation_id === scope.conversationId,
  );
  if (
    !isRecord(matchingConversation) ||
    matchingConversation.research_id !== scope.researchId
  ) {
    throw new VoiceApiError(
      "The selected conversation does not belong to the active research project. Refresh the project conversation before sending voice input.",
      409,
    );
  }
}

export async function transcribeRecording(
  audio: Blob,
  signal: AbortSignal,
): Promise<string> {
  if (!isValidAudioSize(audio.size)) {
    throw new VoiceApiError(
      audio.size === 0
        ? "The recording is empty. Record a clip before transcribing it."
        : "The recording exceeds the 18 MB voice-plugin upload limit. Record a shorter clip.",
    );
  }

  const extension = audioExtensionForMimeType(audio.type);
  const response = await fetch(apiUrl("/api/v1/voice/transcriptions"), {
    method: "POST",
    headers: {
      "Content-Type": audio.type || "application/octet-stream",
      "X-Audio-Filename": "openresearch-recording." + extension,
    },
    body: audio,
    credentials: "same-origin",
    signal,
  });
  if (!response.ok) throw await responseError(response);

  const payload: unknown = await response.json();
  if (!isRecord(payload) || typeof payload.text !== "string" || !payload.text.trim()) {
    throw new VoiceApiError("The speech provider returned an empty transcription.");
  }
  return payload.text.trim();
}

interface StreamPayload {
  token?: unknown;
  detail?: unknown;
  saved?: unknown;
}

export async function sendVoiceConversationTurn(
  scope: VoiceScope,
  content: string,
  onToken: (token: string) => void,
  signal: AbortSignal,
): Promise<string> {
  const normalized = normalizeTranscript(content);
  if (!normalized) throw new VoiceApiError("Enter or edit a transcript before sending.");
  if (normalized.length > 12_000) {
    throw new VoiceApiError("The transcript exceeds the 12,000-character conversation limit.");
  }

  await assertConversationScope(scope, signal);
  const response = await fetch(
    apiUrl("/api/v1/conversations/" + encodeURIComponent(scope.conversationId) + "/messages/stream"),
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content: normalized, modality: "voice_transcription" }),
      credentials: "same-origin",
      signal,
    },
  );

  if (!response.ok) throw await responseError(response);
  if (!response.body) {
    throw new VoiceApiError("The API returned a response without a readable stream.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let saved = false;
  let assistantText = "";

  const processEvent = (block: string): void => {
    let eventName = "message";
    const dataLines: string[] = [];
    for (const line of block.split(/\r?\n/)) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trimStart());
      }
    }
    if (dataLines.length === 0) return;

    let payload: StreamPayload;
    try {
      const parsed: unknown = JSON.parse(dataLines.join("\n"));
      if (!isRecord(parsed)) throw new Error("Expected an event object.");
      payload = parsed as StreamPayload;
    } catch {
      throw new VoiceApiError("The API returned malformed conversation streaming data.");
    }

    if (eventName === "error") {
      throw new VoiceApiError(
        typeof payload.detail === "string" ? payload.detail : "The conversation stream failed.",
      );
    }
    if (eventName === "done") {
      saved = payload.saved === true;
      if (!saved) {
        throw new VoiceApiError("The API did not confirm that the assistant response was saved.");
      }
      return;
    }
    if (typeof payload.token === "string" && payload.token.length > 0) {
      assistantText += payload.token;
      onToken(payload.token);
    }
  };

  try {
    while (!saved) {
      const chunk = await reader.read();
      if (chunk.done) break;
      buffer += decoder.decode(chunk.value, { stream: true });

      while (true) {
        const boundary = /\r?\n\r?\n/.exec(buffer);
        if (!boundary || boundary.index === undefined) break;
        const eventBlock = buffer.slice(0, boundary.index);
        buffer = buffer.slice(boundary.index + boundary[0].length);
        processEvent(eventBlock);
        if (saved) break;
      }
    }

    buffer += decoder.decode();
    if (!saved && buffer.trim()) processEvent(buffer);
    if (!saved) {
      throw new VoiceApiError(
        "The conversation stream ended before the API confirmed the reply was saved.",
      );
    }
    return assistantText.trim();
  } finally {
    if (!saved) await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}

export async function synthesizeSpeech(text: string, signal: AbortSignal): Promise<Blob> {
  const normalized = text.trim();
  if (!normalized) throw new VoiceApiError("There is no assistant response to speak.");
  if (normalized.length > 8_000) {
    throw new VoiceApiError("The assistant response is longer than the speech service limit.");
  }

  const response = await fetch(apiUrl("/api/v1/voice/speech"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: normalized }),
    credentials: "same-origin",
    signal,
  });
  if (!response.ok) throw await responseError(response);
  const audio = await response.blob();
  if (!audio.size) throw new VoiceApiError("The speech provider returned an empty audio response.");
  return audio;
}

export function scopeStillMatches(
  expected: VoiceScope,
  current: VoiceScope | null,
): boolean {
  return isSameConversationScope(expected, current);
}
