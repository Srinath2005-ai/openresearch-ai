import { useCallback, useEffect, useRef, useState } from "react";
import { synthesizeSpeech } from "../api";
import type { VoiceScope } from "../types";
import {
  isSameConversationScope,
  isVoiceRequestCurrent,
  playbackErrorMessage,
} from "../voiceUtils.mjs";
import "./voice.css";

export interface VoiceMessageActionProps {
  text: string;
  messageScope: VoiceScope;
  activeScope: VoiceScope | null;
  voiceConfigured: boolean;
  disabled?: boolean;
  autoPlay?: boolean;
  label?: string;
}

export function VoiceMessageAction({
  text,
  messageScope,
  activeScope,
  voiceConfigured,
  disabled = false,
  autoPlay = false,
  label = "Speak response",
}: VoiceMessageActionProps) {
  const [loading, setLoading] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const activeScopeRef = useRef<VoiceScope | null>(activeScope);
  const autoPlayKeyRef = useRef<string | null>(null);

  activeScopeRef.current = activeScope;

  const scopeMatches = isSameConversationScope(messageScope, activeScope);
  const canSpeak = voiceConfigured && scopeMatches && text.trim().length > 0;

  const releaseAudio = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    if (audioRef.current) {
      audioRef.current.onended = null;
      audioRef.current.onerror = null;
      audioRef.current.pause();
      audioRef.current.src = "";
      audioRef.current = null;
    }
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = null;
    }
  }, []);

  useEffect(() => {
    releaseAudio();
    setLoading(false);
    setPlaying(false);
    setReady(false);
    setError(null);
    autoPlayKeyRef.current = null;
    return releaseAudio;
  }, [
    text,
    messageScope.researchId,
    messageScope.conversationId,
    activeScope?.researchId,
    activeScope?.conversationId,
    releaseAudio,
  ]);

  const playSpeech = useCallback(async () => {
    if (!canSpeak || disabled || loading) return;
    setError(null);

    if (audioRef.current) {
      try {
        audioRef.current.currentTime = 0;
        await audioRef.current.play();
        setPlaying(true);
      } catch {
        setPlaying(false);
        setError(playbackErrorMessage());
      }
      return;
    }

    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);

    try {
      const audio = await synthesizeSpeech(text, controller.signal);
      if (!isVoiceRequestCurrent(messageScope, activeScopeRef.current, controller.signal)) {
        return;
      }

      const url = URL.createObjectURL(audio);
      audioUrlRef.current = url;
      const player = new Audio(url);
      player.onended = () => setPlaying(false);
      player.onerror = () => {
        setPlaying(false);
        setError("The speech audio could not be decoded or played. Try replaying the response.");
      };
      audioRef.current = player;

      await player.play();
      if (!controller.signal.aborted) {
        setReady(true);
        setPlaying(true);
      }
    } catch (requestError) {
      if (requestError instanceof Error && requestError.name === "AbortError") return;
      if (!isVoiceRequestCurrent(messageScope, activeScopeRef.current, controller.signal)) return;
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Could not prepare assistant speech.",
      );
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
        setLoading(false);
      }
    }
  }, [canSpeak, disabled, loading, messageScope, text]);

  const stopPlayback = useCallback(() => {
    if (!audioRef.current) return;
    audioRef.current.pause();
    audioRef.current.currentTime = 0;
    setPlaying(false);
  }, []);

  const replayPlayback = useCallback(async () => {
    if (!audioRef.current) {
      await playSpeech();
      return;
    }
    try {
      audioRef.current.currentTime = 0;
      await audioRef.current.play();
      setPlaying(true);
      setError(null);
    } catch {
      setPlaying(false);
      setError(playbackErrorMessage());
    }
  }, [playSpeech]);

  useEffect(() => {
    if (!autoPlay || !canSpeak || disabled) return;
    const key = messageScope.researchId + ":" + messageScope.conversationId + ":" + text;
    if (autoPlayKeyRef.current === key) return;
    autoPlayKeyRef.current = key;
    void playSpeech();
  }, [autoPlay, canSpeak, disabled, messageScope, playSpeech, text]);

  if (!voiceConfigured) {
    return <span className="voice-inline-muted">Speech output unavailable</span>;
  }
  if (!scopeMatches) return null;

  return (
    <div className="voice-message-actions">
      <button
        className="voice-button voice-button-secondary"
        type="button"
        onClick={() => void playSpeech()}
        disabled={!canSpeak || disabled || loading}
      >
        {loading ? "Preparing speech…" : label}
      </button>
      {playing && (
        <button
          className="voice-button voice-button-quiet"
          type="button"
          onClick={stopPlayback}
          disabled={disabled}
        >
          Stop
        </button>
      )}
      {ready && !playing && (
        <button
          className="voice-button voice-button-quiet"
          type="button"
          onClick={() => void replayPlayback()}
          disabled={disabled}
        >
          Replay
        </button>
      )}
      {error && <span className="voice-inline-error" role="status">{error}</span>}
    </div>
  );
}
