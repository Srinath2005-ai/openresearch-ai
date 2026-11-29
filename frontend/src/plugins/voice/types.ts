export interface VoiceScope {
  researchId: string;
  conversationId: string;
}

export interface VoiceAssistantMessage extends VoiceScope {
  messageId: string;
  content: string;
}

export type VoiceBusyState = "transcribing" | "sending" | null;
