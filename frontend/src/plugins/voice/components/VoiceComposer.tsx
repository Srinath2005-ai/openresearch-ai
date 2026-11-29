import { useCallback, useEffect, useRef, useState } from "react";
import {
  sendVoiceConversationTurn,
  transcribeRecording,
} from "../api";
import type { VoiceScope } from "../types";
import {
  VOICE_MAX_AUDIO_BYTES,
  VOICE_MAX_RECORDING_MS,
  getRecordingErrorMessage,
  isMediaRecordingAvailable,
  isValidAudioSize,
  isVoiceRequestCurrent,
  selectSupportedAudioMimeType,
} from "../voiceUtils.mjs";
import { VoiceMessageAction } from "./VoiceMessageAction";
import "./voice.css";

export interface VoiceComposerProps {
  researchId: string | null;
  conversationId: string | null;
  voiceConfigured: boolean;
  conversationReady?: boolean;
  disabled?: boolean;
  onConversationUpdated?: (conversationId: string) => void | Promise<void>;
}

function formatDuration(totalSeconds: number): string {
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return String(minutes).padStart(2, "0") + ":" + String(seconds).padStart(2, "0");
}

function errorName(error: unknown): string {
  return error instanceof Error && "name" in error ? String(error.name) : "";
}

export function VoiceComposer({
  researchId,
  conversationId,
  voiceConfigured,
  conversationReady = true,
  disabled = false,
  onConversationUpdated,
}: VoiceComposerProps) {
  const [isRecording, setIsRecording] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [recordingBlob, setRecordingBlob] = useState<Blob | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [transcript, setTranscript] = useState("");
  const [busy, setBusy] = useState<"transcribing" | "sending" | null>(null);
  const [assistantReply, setAssistantReply] = useState("");
  const [replyKey, setReplyKey] = useState("initial");
  const [autoSpeak, setAutoSpeak] = useState(false);
  const [autoSpeakReply, setAutoSpeakReply] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const bytesRef = useRef(0);
  const recorderErrorRef = useRef<string | null>(null);
  const intervalRef = useRef<number | null>(null);
  const maxDurationTimerRef = useRef<number | null>(null);
  const startTimeRef = useRef(0);
  const requestControllerRef = useRef<AbortController | null>(null);
  const scopeRef = useRef<VoiceScope | null>(null);
  const callbackRef = useRef(onConversationUpdated);
  const mountedRef = useRef(true);

  const hasScope = Boolean(researchId && conversationId);
  const currentScope: VoiceScope | null = hasScope
    ? { researchId: researchId as string, conversationId: conversationId as string }
    : null;
  const scopeKey = currentScope
    ? currentScope.researchId + ":" + currentScope.conversationId
    : "";

  scopeRef.current = currentScope;
  callbackRef.current = onConversationUpdated;

  const currentScopeMatches = useCallback((expected: VoiceScope, signal?: AbortSignal) => {
    return mountedRef.current && isVoiceRequestCurrent(expected, scopeRef.current, signal);
  }, []);

  const clearTimers = useCallback(() => {
    if (intervalRef.current !== null) window.clearInterval(intervalRef.current);
    if (maxDurationTimerRef.current !== null) window.clearTimeout(maxDurationTimerRef.current);
    intervalRef.current = null;
    maxDurationTimerRef.current = null;
  }, []);

  const releaseMediaStream = useCallback(() => {
    mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
    mediaStreamRef.current = null;
  }, []);

  const discardRecorder = useCallback(() => {
    clearTimers();
    const recorder = recorderRef.current;
    recorderRef.current = null;
    if (recorder) {
      recorder.ondataavailable = null;
      recorder.onstop = null;
      recorder.onerror = null;
      if (recorder.state !== "inactive") {
        try {
          recorder.stop();
        } catch {
          // The browser may already have stopped the recorder.
        }
      }
    }
    releaseMediaStream();
    chunksRef.current = [];
    bytesRef.current = 0;
    recorderErrorRef.current = null;
  }, [clearTimers, releaseMediaStream]);

  useEffect(() => {
    mountedRef.current = true;
    scopeRef.current = currentScope;
    return () => {
      mountedRef.current = false;
      scopeRef.current = null;
      requestControllerRef.current?.abort();
      requestControllerRef.current = null;
      discardRecorder();
    };
  }, [discardRecorder]);

  useEffect(() => {
    if (!recordingBlob) {
      setPreviewUrl(null);
      return undefined;
    }
    const url = URL.createObjectURL(recordingBlob);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [recordingBlob]);

  useEffect(() => {
    requestControllerRef.current?.abort();
    requestControllerRef.current = null;
    discardRecorder();
    setIsRecording(false);
    setRecordingSeconds(0);
    setRecordingBlob(null);
    setTranscript("");
    setBusy(null);
    setAssistantReply("");
    setAutoSpeakReply(false);
    setStatus(null);
    setError(null);
    return () => {
      requestControllerRef.current?.abort();
      requestControllerRef.current = null;
      discardRecorder();
    };
  }, [scopeKey, discardRecorder]);

  useEffect(() => {
    if (!disabled) return;
    requestControllerRef.current?.abort();
    requestControllerRef.current = null;
    setBusy(null);
    if (isRecording) {
      discardRecorder();
      setIsRecording(false);
      setError("Recording stopped because the conversation is busy.");
    }
  }, [disabled, isRecording, discardRecorder]);

  const stopRecording = useCallback(() => {
    clearTimers();
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== "inactive") {
      try {
        recorder.stop();
      } catch {
        discardRecorder();
        setIsRecording(false);
        setError("The browser could not finish the recording. Please retake it.");
      }
    }
  }, [clearTimers, discardRecorder]);

  const startRecording = useCallback(async () => {
    if (!voiceConfigured || disabled || busy || !currentScope) return;
    setError(null);
    setStatus(null);
    setRecordingBlob(null);
    setTranscript("");
    setAssistantReply("");
    setAutoSpeakReply(false);

    const mediaRecorderApi = typeof MediaRecorder === "undefined" ? undefined : MediaRecorder;
    const mediaDevicesApi = typeof navigator === "undefined" ? undefined : navigator.mediaDevices;
    if (
      !mediaRecorderApi ||
      !mediaDevicesApi ||
      typeof mediaDevicesApi.getUserMedia !== "function" ||
      !isMediaRecordingAvailable(mediaRecorderApi, mediaDevicesApi)
    ) {
      setError("This browser does not support microphone recording. Use a recent browser with MediaRecorder and microphone access.");
      return;
    }

    const requestedScope = currentScope;
    try {
      const stream = await mediaDevicesApi.getUserMedia({ audio: true });
      if (!mountedRef.current || !currentScopeMatches(requestedScope)) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }

      const mimeType = selectSupportedAudioMimeType(mediaRecorderApi);
      let recorder: MediaRecorder;
      try {
        recorder = mimeType
          ? new MediaRecorder(stream, { mimeType, audioBitsPerSecond: 64_000 })
          : new MediaRecorder(stream);
      } catch {
        stream.getTracks().forEach((track) => track.stop());
        throw new DOMException("No supported recording format is available.", "NotSupportedError");
      }

      mediaStreamRef.current = stream;
      recorderRef.current = recorder;
      chunksRef.current = [];
      bytesRef.current = 0;
      recorderErrorRef.current = null;

      recorder.ondataavailable = (event: BlobEvent) => {
        if (!event.data.size) return;
        bytesRef.current += event.data.size;
        chunksRef.current.push(event.data);
        if (bytesRef.current > VOICE_MAX_AUDIO_BYTES) {
          recorderErrorRef.current = "The recording exceeded the upload limit. Record a shorter clip.";
          if (recorder.state !== "inactive") recorder.stop();
        }
      };

      recorder.onerror = () => {
        recorderErrorRef.current = "The browser encountered an audio recording error. Please retake the clip.";
        if (recorder.state !== "inactive") recorder.stop();
      };

      recorder.onstop = () => {
        clearTimers();
        releaseMediaStream();
        recorderRef.current = null;
        setIsRecording(false);
        if (!currentScopeMatches(requestedScope)) {
          chunksRef.current = [];
          return;
        }

        const chunks = chunksRef.current;
        chunksRef.current = [];
        const selectedType = recorder.mimeType || chunks[0]?.type || "application/octet-stream";
        const blob = new Blob(chunks, { type: selectedType });
        const recorderError = recorderErrorRef.current;
        recorderErrorRef.current = null;

        if (recorderError) {
          setRecordingBlob(null);
          setError(recorderError);
        } else if (!isValidAudioSize(blob.size)) {
          setRecordingBlob(null);
          setError("No audio was captured. Check your microphone and record again.");
        } else {
          setRecordingBlob(blob);
          setStatus("Recording ready. Preview it, then transcribe.");
        }
      };

      recorder.start(1000);
      setIsRecording(true);
      setRecordingSeconds(0);
      startTimeRef.current = Date.now();
      intervalRef.current = window.setInterval(() => {
        setRecordingSeconds(Math.floor((Date.now() - startTimeRef.current) / 1000));
      }, 500);
      maxDurationTimerRef.current = window.setTimeout(() => {
        setStatus("The 3-minute recording limit was reached.");
        stopRecording();
      }, VOICE_MAX_RECORDING_MS);
    } catch (recordingError) {
      discardRecorder();
      if (mountedRef.current && currentScopeMatches(requestedScope)) {
        setIsRecording(false);
        setError(getRecordingErrorMessage(errorName(recordingError)));
      }
    }
  }, [
    voiceConfigured,
    disabled,
    busy,
    currentScope,
    currentScopeMatches,
    clearTimers,
    releaseMediaStream,
    discardRecorder,
    stopRecording,
  ]);

  const handleRetake = useCallback(() => {
    discardRecorder();
    setRecordingBlob(null);
    setTranscript("");
    setAssistantReply("");
    setAutoSpeakReply(false);
    setRecordingSeconds(0);
    setError(null);
    setStatus(null);
  }, [discardRecorder]);

  const handleTranscribe = useCallback(async () => {
    if (!recordingBlob || !currentScope || !voiceConfigured || disabled || busy) return;
    const requestedScope = currentScope;
    const controller = new AbortController();
    requestControllerRef.current = controller;
    setBusy("transcribing");
    setError(null);
    setStatus("Sending the recording to the configured speech provider…");

    try {
      const text = await transcribeRecording(recordingBlob, controller.signal);
      if (!currentScopeMatches(requestedScope, controller.signal)) return;
      setTranscript(text);
      setStatus("Transcription ready. Edit it before sending to the project conversation.");
    } catch (transcriptionError) {
      if (errorName(transcriptionError) !== "AbortError" &&
          currentScopeMatches(requestedScope, controller.signal)) {
        setError(
          transcriptionError instanceof Error
            ? transcriptionError.message
            : "Transcription failed. Try again.",
        );
        setStatus(null);
      }
    } finally {
      if (requestControllerRef.current === controller) requestControllerRef.current = null;
      if (currentScopeMatches(requestedScope)) setBusy(null);
    }
  }, [recordingBlob, currentScope, voiceConfigured, disabled, busy, currentScopeMatches]);

  const handleSendTranscript = useCallback(async () => {
    const content = transcript.trim();
    if (!content || !currentScope || !conversationReady || disabled || busy) return;

    const requestedScope = currentScope;
    const controller = new AbortController();
    requestControllerRef.current = controller;
    const nextReplyKey = String(Date.now()) + ":" + requestedScope.conversationId;
    setReplyKey(nextReplyKey);
    setAssistantReply("");
    setAutoSpeakReply(false);
    setBusy("sending");
    setError(null);
    setStatus("Sending the edited transcript to this project's conversation…");

    try {
      const reply = await sendVoiceConversationTurn(
        requestedScope,
        content,
        (token) => {
          if (currentScopeMatches(requestedScope, controller.signal)) {
            setAssistantReply((previous) => previous + token);
          }
        },
        controller.signal,
      );

      if (!currentScopeMatches(requestedScope, controller.signal)) return;
      setAssistantReply(reply);
      setRecordingBlob(null);
      setStatus("Assistant response saved in this conversation.");
      try {
        await callbackRef.current?.(requestedScope.conversationId);
      } catch {
        setStatus("Assistant response saved. Refresh the conversation to update its history.");
      }
      if (currentScopeMatches(requestedScope, controller.signal)) setAutoSpeakReply(autoSpeak);
    } catch (sendError) {
      if (errorName(sendError) !== "AbortError" &&
          currentScopeMatches(requestedScope, controller.signal)) {
        setError(
          sendError instanceof Error
            ? sendError.message
            : "Could not send the transcript to the conversation.",
        );
        setStatus(null);
        try {
          await callbackRef.current?.(requestedScope.conversationId);
        } catch {
          // Preserve the original send/stream error.
        }
      }
    } finally {
      if (requestControllerRef.current === controller) requestControllerRef.current = null;
      if (currentScopeMatches(requestedScope)) setBusy(null);
    }
  }, [
    transcript,
    currentScope,
    conversationReady,
    disabled,
    busy,
    autoSpeak,
    currentScopeMatches,
  ]);

  const localBusy = busy !== null;
  const responseReady = Boolean(assistantReply.trim());

  return (
    <section className="voice-panel" aria-label="Turn-based voice conversation">
      <div className="voice-panel-heading">
        <div className="voice-heading-icon" aria-hidden="true">♫</div>
        <div className="voice-heading-copy">
          <div className="voice-eyebrow">VOICE INPUT</div>
          <h3>Speak to your research assistant</h3>
          <p>Record → transcribe → review → send → optionally speak the reply</p>
        </div>
        <span className="voice-mode-pill">Turn-based</span>
      </div>

      <p className="voice-privacy-note">
        Your recording stays in this browser until you submit it. Transcription sends audio to
        the speech provider configured by this server. The edited transcript is sent to the
        selected project conversation; speaking a reply sends assistant text to that speech
        provider. This feature does not listen continuously.
      </p>

      {!hasScope && (
        <div className="voice-inline-notice" role="status">
          Select a research project and its conversation before using voice input.
        </div>
      )}

      {!voiceConfigured && (
        <div className="voice-inline-notice" role="status">
          Voice is not configured on the backend. Set OPENRESEARCH_AUDIO_BASE_URL and the
          speech model settings to enable recording and spoken replies. Text chat remains
          available.
        </div>
      )}

      {voiceConfigured && (
        <>
          <div className="voice-recording-row">
            {isRecording ? (
              <>
                <span className="voice-recording-indicator" aria-hidden="true" />
                <strong>Recording {formatDuration(recordingSeconds)}</strong>
                <button
                  className="voice-button voice-button-danger"
                  type="button"
                  onClick={stopRecording}
                  disabled={disabled}
                >
                  Stop recording
                </button>
              </>
            ) : (
              <button
                className="voice-button voice-button-primary"
                type="button"
                onClick={() => void startRecording()}
                disabled={!hasScope || disabled || localBusy}
              >
                Start recording
              </button>
            )}
            <span className="voice-limit-note">
              Up to 3 minutes · {Math.round(VOICE_MAX_AUDIO_BYTES / (1024 * 1024))} MB
            </span>
          </div>

          {recordingBlob && previewUrl && (
            <div className="voice-preview">
              <label htmlFor="voice-recording-preview">Recording preview</label>
              <audio id="voice-recording-preview" controls preload="metadata" src={previewUrl} />
              <div className="voice-action-row">
                <button
                  className="voice-button voice-button-secondary"
                  type="button"
                  onClick={handleRetake}
                  disabled={disabled || localBusy}
                >
                  Retake
                </button>
                <button
                  className="voice-button voice-button-primary"
                  type="button"
                  onClick={() => void handleTranscribe()}
                  disabled={disabled || localBusy}
                >
                  {busy === "transcribing" ? "Transcribing…" : "Transcribe recording"}
                </button>
              </div>
            </div>
          )}

          {transcript.length > 0 && (
            <div className="voice-transcript">
              <label htmlFor="voice-transcript">Edit transcription before sending</label>
              <textarea
                id="voice-transcript"
                value={transcript}
                onChange={(event) => setTranscript(event.target.value)}
                rows={4}
                maxLength={12_000}
                disabled={disabled || busy === "sending"}
              />
              <div className="voice-transcript-footer">
                <span>{transcript.length.toLocaleString()} / 12,000 characters</span>
                <button
                  className="voice-button voice-button-primary"
                  type="button"
                  onClick={() => void handleSendTranscript()}
                  disabled={!conversationReady || disabled || localBusy || !transcript.trim()}
                >
                  {busy === "sending" ? "Sending to conversation…" : "Send to conversation"}
                </button>
              </div>
              {!conversationReady && (
                <p className="voice-inline-muted">
                  Conversation model is not configured. You can edit the transcript, but sending
                  requires a configured conversation model.
                </p>
              )}
            </div>
          )}

          <label className="voice-auto-speak">
            <input
              type="checkbox"
              checked={autoSpeak}
              onChange={(event) => setAutoSpeak(event.target.checked)}
              disabled={disabled || localBusy}
            />
            <span>Automatically speak the assistant reply after a voice turn</span>
          </label>

          {responseReady && currentScope && (
            <div className="voice-assistant-reply">
              <div className="voice-reply-heading">Assistant response</div>
              <p>{assistantReply}</p>
              <VoiceMessageAction
                key={replyKey}
                text={assistantReply}
                messageScope={currentScope}
                activeScope={currentScope}
                voiceConfigured={voiceConfigured}
                disabled={disabled || localBusy}
                autoPlay={autoSpeakReply}
                label="Speak response"
              />
            </div>
          )}
        </>
      )}

      {status && <div className="voice-inline-notice" role="status">{status}</div>}
      {error && <div className="voice-inline-error" role="alert">{error}</div>}
    </section>
  );
}
