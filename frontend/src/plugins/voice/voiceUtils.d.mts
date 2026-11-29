export declare const VOICE_MAX_AUDIO_BYTES: number;
export declare const VOICE_MAX_RECORDING_MS: number;

export interface MediaRecorderProbe {
  isTypeSupported?: (mimeType: string) => boolean;
}
export interface VoiceScopeLike {
  researchId: string;
  conversationId: string;
}

export declare function selectSupportedAudioMimeType(
  mediaRecorder: MediaRecorderProbe | null | undefined,
): string | undefined;
export declare function isMediaRecordingAvailable(
  mediaRecorder: unknown,
  mediaDevices: unknown,
): boolean;
export declare function getRecordingErrorMessage(errorName: string): string;
export declare function isValidAudioSize(byteLength: number, maxBytes?: number): boolean;
export declare function audioExtensionForMimeType(mimeType: string): string;
export declare function normalizeTranscript(value: unknown): string;
export declare function isSameConversationScope(
  expected: VoiceScopeLike | null | undefined,
  current: VoiceScopeLike | null | undefined,
): boolean;
export declare function isVoiceRequestCurrent(
  expected: VoiceScopeLike | null | undefined,
  current: VoiceScopeLike | null | undefined,
  signal: AbortSignal | null | undefined,
): boolean;
export declare function playbackErrorMessage(): string;
export declare function voiceApiErrorMessage(status: number, detail: unknown): string;
