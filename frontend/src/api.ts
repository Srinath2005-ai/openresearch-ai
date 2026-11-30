import { authenticatedFetch } from "./auth/keycloak";
import type {
  Conversation,
  ConversationMessage,
  HealthResponse,
  ResearchCase,
  ResearchCaseCreate,
} from "./types";
import type { PluginRuntimeSnapshot } from "./plugins/types.ts";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

function apiUrl(path: string): string {
  return `${API_BASE_URL}${path}`;
}

async function responseError(response: Response): Promise<Error> {
  let message = `Request failed (${response.status})`;

  try {
    const payload: unknown = await response.json();
    if (
      payload &&
      typeof payload === "object" &&
      "detail" in payload
    ) {
      const detail = payload.detail;
      message = typeof detail === "string" ? detail : (JSON.stringify(detail) ?? String(detail));
    }
  } catch {
    const text = await response.text().catch(() => "");
    if (text) message = text.slice(0, 800);
  }

  return new Error(message);
}

async function requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await authenticatedFetch(apiUrl(path), {
    ...init,
    headers,
    credentials: "same-origin",
  });

  if (!response.ok) {
    throw await responseError(response);
  }

  return (await response.json()) as T;
}

export function getPluginStatus(signal?: AbortSignal): Promise<PluginRuntimeSnapshot> {
  return requestJson<PluginRuntimeSnapshot>("/api/v1/plugins", { signal });
}

export function getHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/health");
}

export function getResearchCases(): Promise<ResearchCase[]> {
  return requestJson<ResearchCase[]>("/api/v1/research/cases?limit=100");
}

export function createResearchCase(
  payload: ResearchCaseCreate,
): Promise<ResearchCase> {
  return requestJson<ResearchCase>("/api/v1/research/cases", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getConversations(): Promise<Conversation[]> {
  return requestJson<Conversation[]>("/api/v1/conversations?limit=200");
}

export function createConversation(
  researchId: string,
  title: string,
): Promise<Conversation> {
  return requestJson<Conversation>("/api/v1/conversations", {
    method: "POST",
    body: JSON.stringify({ research_id: researchId, title }),
  });
}

export function getConversationMessages(
  conversationId: string,
): Promise<ConversationMessage[]> {
  return requestJson<ConversationMessage[]>(
    `/api/v1/conversations/${conversationId}/messages?limit=100`,
  );
}

interface StreamPayload {
  token?: unknown;
  detail?: unknown;
  saved?: unknown;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

export async function streamConversationMessage(
  conversationId: string,
  content: string,
  onToken: (token: string) => void,
  signal: AbortSignal,
): Promise<void> {
  const response = await authenticatedFetch(
    apiUrl(`/api/v1/conversations/${conversationId}/messages/stream`),
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content, modality: "text" }),
      credentials: "same-origin",
      signal,
    },
  );

  if (!response.ok) {
    throw await responseError(response);
  }
  if (!response.body) {
    throw new Error("The API returned a response without a readable stream.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let completed = false;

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
      if (!isRecord(parsed)) {
        throw new Error("Expected an event object.");
      }
      payload = parsed as StreamPayload;
    } catch {
      throw new Error("The API returned malformed streaming data.");
    }

    if (eventName === "error") {
      throw new Error(
        typeof payload.detail === "string"
          ? payload.detail
          : "The model stream failed.",
      );
    }

    if (eventName === "done") {
      completed = payload.saved === true;
      return;
    }

    if (typeof payload.token === "string" && payload.token.length > 0) {
      onToken(payload.token);
    }
  };

  try {
    while (!completed) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      let boundary = buffer.indexOf("\n\n");

      while (boundary >= 0) {
        const block = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        processEvent(block);
        if (completed) break;
        boundary = buffer.indexOf("\n\n");
      }
    }

    if (!completed) {
      throw new Error("The response stream ended before the API confirmed it was saved.");
    }
  } finally {
    if (!completed) {
      await reader.cancel().catch(() => undefined);
    }
    reader.releaseLock();
  }
}
