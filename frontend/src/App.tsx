import { useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import {
  createConversation,
  createResearchCase,
  getConversationMessages,
  getConversations,
  getHealth,
  getPluginStatus,
  getResearchCases,
  streamConversationMessage,
} from "./api";
import type {
  ConversationMessage,
  HealthResponse,
  ResearchCase,
} from "./types";
import { PluginHost } from "./components/plugins/PluginHost.ts";
import { PluginSlot } from "./components/plugins/PluginSlot.ts";
import type { PluginHostState } from "./plugins/types.ts";

const starterPrompts = [
  {
    title: "Map the evidence",
    description: "Find the main findings, study types and disagreements.",
    prompt:
      "Build an evidence map for my research question. Identify the main study types, reported findings, disagreements, and important limitations. Clearly cite the available project evidence.",
  },
  {
    title: "Find research gaps",
    description: "Separate unanswered questions from unreported details.",
    prompt:
      "Identify potential research gaps for this question. Distinguish work explicitly reported as not performed, information not reported, and questions not found in the reviewed material.",
  },
  {
    title: "Plan an investigation",
    description: "Turn the question into a staged research plan.",
    prompt:
      "Help me plan a rigorous investigation. Break it into stages, specify the evidence and data needed, list assumptions and risks, and identify where human approval is required.",
  },
];

function shortDate(value: string): string {
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
  }).format(new Date(value));
}

function friendlyError(error: unknown): string {
  return error instanceof Error ? error.message : "An unexpected error occurred.";
}

function policyLabel(policy: ResearchCase["model_data_policy"]): string {
  if (policy === "hybrid_approved") return "Hybrid approved";
  if (policy === "cloud_allowed") return "Cloud allowed";
  return "Local only";
}

function MessageBubble({ message }: { message: ConversationMessage }) {
  const isUser = message.role === "user";
  return (
    <article className={`message-row ${isUser ? "message-row-user" : "message-row-assistant"}`}>
      {!isUser && <div className="assistant-mark" aria-hidden="true">✳</div>}
      <div className="message-content">
        <div className="message-author">{isUser ? "You" : "OpenResearch"}</div>
        <div className="message-text">{message.content}</div>
        <div className="message-time">{shortDate(message.created_at)}</div>
      </div>
      {isUser && <div className="user-mark" aria-hidden="true">Y</div>}
    </article>
  );
}

function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [pluginState, setPluginState] = useState<PluginHostState>({ phase: "loading", statuses: [] });
  const [backendError, setBackendError] = useState<string | null>(null);
  const [cases, setCases] = useState<ResearchCase[]>([]);
  const [activeCaseId, setActiveCaseId] = useState<string | null>(null);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ConversationMessage[]>([]);
  const [loadingWorkspace, setLoadingWorkspace] = useState(true);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [streamText, setStreamText] = useState("");
  const [streamError, setStreamError] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [newQuestion, setNewQuestion] = useState("");
  const [newDiscipline, setNewDiscipline] = useState("Biomedical research");
  const [newContext, setNewContext] = useState("");
  const [newConstraints, setNewConstraints] = useState("");
  const [filter, setFilter] = useState("");
  const requestSequence = useRef(0);
  const abortController = useRef<AbortController | null>(null);
  const messageEnd = useRef<HTMLDivElement | null>(null);

  const activeCase = useMemo(
    () => cases.find((item) => item.research_id === activeCaseId) ?? null,
    [activeCaseId, cases],
  );

  useEffect(() => {
    let mounted = true;

    async function loadWorkspace() {
      setLoadingWorkspace(true);
      const [healthResult, casesResult] = await Promise.allSettled([
        getHealth(),
        getResearchCases(),
      ]);

      if (!mounted) return;

      if (healthResult.status === "fulfilled") {
        setHealth(healthResult.value);
        setBackendError(null);
      } else {
        setBackendError(friendlyError(healthResult.reason));
      }

      if (casesResult.status === "fulfilled") {
        setCases(casesResult.value);
        const savedId = window.localStorage.getItem("openresearch.activeCase");
        const initialId = casesResult.value.some((item) => item.research_id === savedId)
          ? savedId
          : (casesResult.value[0]?.research_id ?? null);
        setActiveCaseId(initialId);
      } else {
        setBackendError((previous) => previous ?? friendlyError(casesResult.reason));
      }

      setLoadingWorkspace(false);
    }

    void loadWorkspace();
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setPluginState({ phase: "loading", statuses: [] });
    getPluginStatus(controller.signal)
      .then((snapshot) => {
        if (!controller.signal.aborted) {
          setPluginState({ phase: "ready", statuses: snapshot.plugins });
        }
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setPluginState({
            phase: "error",
            statuses: [],
            errorMessage: friendlyError(error),
          });
        }
      });
    return () => controller.abort();
  }, [activeCaseId]);

  useEffect(() => {
    const sequence = ++requestSequence.current;

    if (!activeCaseId) {
      setConversationId(null);
      setMessages([]);
      setLoadingMessages(false);
      return;
    }

    const researchId = activeCaseId;
    window.localStorage.setItem("openresearch.activeCase", researchId);
    setConversationId(null);
    setMessages([]);
    setStreamError(null);
    setLoadingMessages(true);

    async function loadConversation() {
      try {
        const existing = await getConversations();
        if (sequence !== requestSequence.current) return;
        let conversation = existing.find((item) => item.research_id === researchId);

        if (!conversation) {
          const currentCase = cases.find((item) => item.research_id === activeCaseId);
          conversation = await createConversation(
            researchId,
            currentCase ? currentCase.question.slice(0, 90) : "Research conversation",
          );
        }

        if (sequence !== requestSequence.current) return;
        setConversationId(conversation.conversation_id);

        const history = await getConversationMessages(conversation.conversation_id);
        if (sequence !== requestSequence.current) return;
        setMessages(history);
      } catch (error) {
        if (sequence === requestSequence.current) {
          setStreamError(friendlyError(error));
        }
      } finally {
        if (sequence === requestSequence.current) {
          setLoadingMessages(false);
        }
      }
    }

    void loadConversation();

    return () => {
      requestSequence.current += 1;
    };
  }, [activeCaseId, cases]);

  useEffect(() => {
    messageEnd.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, streamText, isSending]);

  async function handleCreateCase(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (newQuestion.trim().length < 12) return;

    setCreating(true);
    setBackendError(null);
    try {
      const created = await createResearchCase({
        question: newQuestion.trim(),
        discipline: newDiscipline.trim() || "Biomedical research",
        context: newContext.trim() || undefined,
        constraints: newConstraints
          .split("\n")
          .map((item) => item.trim())
          .filter(Boolean),
      });
      setCases((previous) => [created, ...previous]);
      setActiveCaseId(created.research_id);
      setCreateOpen(false);
      setNewQuestion("");
      setNewContext("");
      setNewConstraints("");
    } catch (error) {
      setBackendError(friendlyError(error));
    } finally {
      setCreating(false);
    }
  }

  async function refreshMessages(id: string) {
    try {
      const history = await getConversationMessages(id);
      setMessages(history);
    } catch (error) {
      setStreamError(friendlyError(error));
    }
  }

  async function handleSend(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    const content = draft.trim();
    if (!content || !conversationId || isSending) return;

    const currentConversation = conversationId;
    const controller = new AbortController();
    abortController.current = controller;
    setDraft("");
    setStreamText("");
    setStreamError(null);
    setIsSending(true);
    setMessages((previous) => [
      ...previous,
      {
        message_id: `pending-${Date.now()}`,
        conversation_id: currentConversation,
        role: "user",
        content,
        modality: "text",
        created_at: new Date().toISOString(),
      },
    ]);

    try {
      await streamConversationMessage(
        currentConversation,
        content,
        (token) => setStreamText((previous) => previous + token),
        controller.signal,
      );
      await refreshMessages(currentConversation);
      setStreamText("");
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        setStreamError(
          "Generation stopped. The user message is saved; an incomplete assistant reply is not stored.",
        );
      } else {
        setStreamError(friendlyError(error));
      }
      await refreshMessages(currentConversation);
      setStreamText("");
    } finally {
      abortController.current = null;
      setIsSending(false);
    }
  }

  function handleComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void handleSend();
    }
  }

  function chooseCase(id: string) {
    if (id === activeCaseId) return;
    abortController.current?.abort();
    setActiveCaseId(id);
    setStreamText("");
    setStreamError(null);
  }

  const visibleCases = cases.filter((item) =>
    item.question.toLowerCase().includes(filter.trim().toLowerCase()),
  );

  const modelConfigured = health?.llm_configured === true;
  const connected = health?.status === "ok" && !backendError;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-lockup">
          <div className="brand-symbol">✳</div>
          <div>
            <div className="brand-name">OpenResearch</div>
            <div className="brand-caption">SCIENTIFIC WORKSPACE</div>
          </div>
        </div>

        <button className="new-research-button" onClick={() => setCreateOpen(true)}>
          <span className="plus-symbol">＋</span>
          <span>New research project</span>
        </button>

        <div className="sidebar-section">
          <div className="sidebar-heading">
            <span>YOUR PROJECTS</span>
            <span className="project-count">{cases.length}</span>
          </div>
          <label className="project-search">
            <span aria-hidden="true">⌕</span>
            <input
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
              placeholder="Find a project"
              aria-label="Find a research project"
            />
          </label>
          <div className="project-list">
            {loadingWorkspace && <div className="sidebar-empty">Loading projects…</div>}
            {!loadingWorkspace && visibleCases.length === 0 && (
              <div className="sidebar-empty">
                {cases.length === 0 ? "Your projects will appear here." : "No matching projects."}
              </div>
            )}
            {visibleCases.map((item) => (
              <button
                className={`project-item ${item.research_id === activeCaseId ? "project-item-active" : ""}`}
                key={item.research_id}
                onClick={() => chooseCase(item.research_id)}
                title={item.question}
              >
                <span className="project-icon">◇</span>
                <span className="project-copy">
                  <span className="project-title">{item.question}</span>
                  <span className="project-meta">
                    {item.discipline || "Research"} · {shortDate(item.created_at)}
                  </span>
                </span>
                {item.research_id === activeCaseId && <span className="active-indicator" />}
              </button>
            ))}
          </div>
        </div>

        <div className="sidebar-bottom">
          <div className="connection-row">
            <span className={`status-dot ${connected ? "status-online" : "status-offline"}`} />
            <span>{connected ? "Backend connected" : "Backend unavailable"}</span>
          </div>
          <div className="connection-row">
            <span className={`status-dot ${modelConfigured ? "status-online" : "status-muted"}`} />
            <span>{modelConfigured ? "Language model configured" : "Language model not configured"}</span>
          </div>
          <div className="sidebar-footer-note">
            Research outputs remain linked to their source records and project context.
          </div>
          <div className="profile-row">
            <div className="profile-avatar">OR</div>
            <div className="profile-copy">
              <strong>Local workspace</strong>
              <span>Development environment</span>
            </div>
            <span className="profile-menu" aria-hidden="true">•••</span>
          </div>
        </div>
      </aside>

      <main className="main-panel">
        <header className="topbar">
          <div className="breadcrumbs">
            <span>Workspace</span>
            <span className="breadcrumb-separator">/</span>
            <strong>{activeCase ? "Research conversation" : "Overview"}</strong>
          </div>
          <select
            className="mobile-project-select"
            value={activeCaseId ?? ""}
            onChange={(event) => chooseCase(event.target.value)}
            aria-label="Select research project"
          >
            <option value="" disabled>Select a project</option>
            {cases.map((item) => (
              <option key={item.research_id} value={item.research_id}>
                {item.question}
              </option>
            ))}
          </select>
          <div className="topbar-actions">
            <div className={`backend-pill ${connected ? "backend-pill-online" : "backend-pill-offline"}`}>
              <span className="status-dot" />
              {connected ? "API online" : "API offline"}
            </div>
            {activeCase && (
              <div className="policy-pill">{policyLabel(activeCase.model_data_policy)}</div>
            )}
          </div>
        </header>

        {backendError && (
          <div className="global-error" role="alert">
            <strong>Backend connection problem</strong>
            <span>{backendError}</span>
            <span>Start the FastAPI service on 127.0.0.1:8000, then refresh this page.</span>
          </div>
        )}

        <PluginHost state={pluginState} project={activeCase ? { project_id: activeCase.research_id } : null}>
        <div className="workspace-content">
          <section className="conversation-column">
            {activeCase ? (
              <>
                <div className="conversation-heading">
                  <div>
                    <div className="eyebrow">ACTIVE RESEARCH PROJECT</div>
                    <h1>{activeCase.question}</h1>
                    <div className="heading-meta">
                      <span>{activeCase.discipline || "Biomedical research"}</span>
                      <span className="meta-divider">•</span>
                      <span>Created {shortDate(activeCase.created_at)}</span>
                    </div>
                  </div>
                  <div className="heading-mark">✳</div>
                </div>

                <div className="message-list" aria-live="polite">
                  {loadingMessages && (
                    <div className="loading-history">
                      <span className="loading-spinner" />
                      Loading conversation history…
                    </div>
                  )}

                  {!loadingMessages && messages.length === 0 && !isSending && (
                    <div className="welcome-panel">
                      <div className="welcome-icon">✳</div>
                      <div className="eyebrow">YOUR RESEARCH ASSISTANT</div>
                      <h2>Where should we start?</h2>
                      <p>
                        Explore the literature, structure an investigation, or examine what is
                        known and what remains uncertain. Your project context stays attached
                        to this conversation.
                      </p>
                      <div className="prompt-grid">
                        {starterPrompts.map((item) => (
                          <button
                            className="prompt-card"
                            key={item.title}
                            onClick={() => setDraft(item.prompt)}
                          >
                            <span className="prompt-arrow">↗</span>
                            <strong>{item.title}</strong>
                            <span>{item.description}</span>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {messages.map((message) => (
                    <MessageBubble key={message.message_id} message={message} />
                  ))}

                  {isSending && (
                    <article className="message-row message-row-assistant">
                      <div className="assistant-mark" aria-hidden="true">✳</div>
                      <div className="message-content">
                        <div className="message-author">OpenResearch <span className="streaming-label">GENERATING</span></div>
                        {streamText ? (
                          <div className="message-text">{streamText}</div>
                        ) : (
                          <div className="thinking-indicator">
                            <span />
                            <span />
                            <span />
                          </div>
                        )}
                      </div>
                    </article>
                  )}

                  {streamError && (
                    <div className="stream-notice" role="status">
                      <span>Conversation notice</span>
                      {streamError}
                    </div>
                  )}
                  <div ref={messageEnd} />
                </div>

                <div className="composer-wrap">
                  {!modelConfigured && (
                    <div className="model-warning">
                      A language model is not configured on the backend. You can inspect project
                      records, but chat is unavailable until a provider is configured.
                    </div>
                  )}
                  <form className="composer" onSubmit={(event) => void handleSend(event)}>
                    <textarea
                      value={draft}
                      onChange={(event) => setDraft(event.target.value)}
                      onKeyDown={handleComposerKeyDown}
                      placeholder="Ask a question about this research project…"
                      rows={2}
                      maxLength={12_000}
                      disabled={!conversationId || isSending || !modelConfigured}
                      aria-label="Message OpenResearch"
                    />
                    <div className="composer-bottom">
                      <div className="composer-hint">
                        <span className="keyboard-key">↵</span> to send
                        <span className="hint-divider">·</span>
                        <span className="keyboard-key">⇧ ↵</span> for a new line
                      </div>
                      <div className="composer-actions">
                        <span className="character-count">{draft.length.toLocaleString()} / 12,000</span>
                        {isSending ? (
                          <button
                            className="stop-button"
                            type="button"
                            onClick={() => abortController.current?.abort()}
                          >
                            <span className="stop-square" /> Stop
                          </button>
                        ) : (
                          <button
                            className="send-button"
                            type="submit"
                            disabled={!draft.trim() || !conversationId || !modelConfigured}
                            aria-label="Send message"
                          >
                            <span>Send</span>
                            <span className="send-arrow">↑</span>
                          </button>
                        )}
                      </div>
                    </div>
                  </form>
                  <div className="composer-disclaimer">
                    AI-generated responses can be wrong. Verify scientific claims against cited sources.
                  </div>
                </div>
              </>
            ) : (
              <div className="empty-workspace">
                <div className="empty-orbit"><span>✳</span></div>
                <div className="eyebrow">OPENRESEARCH AI</div>
                <h1>A clearer way to investigate science.</h1>
                <p>
                  Create a biomedical research project to organise the question, discuss the
                  evidence, and build a traceable investigation.
                </p>
                <button className="primary-button" onClick={() => setCreateOpen(true)}>
                  <span>＋</span> Create your first project
                </button>
                <div className="empty-capabilities">
                  <div><strong>01</strong><span>Discover literature</span></div>
                  <div><strong>02</strong><span>Map the evidence</span></div>
                  <div><strong>03</strong><span>Plan next steps</span></div>
                </div>
              </div>
            )}
          </section>

          <aside className="context-column">
            <div className="context-header">
              <div className="eyebrow">PROJECT CONTEXT</div>
              <span className="context-menu">•••</span>
            </div>
            {activeCase ? (
              <>
                <div className="context-card">
                  <div className="context-card-title">Research brief</div>
                  <p>{activeCase.context || "No additional background has been added to this project yet."}</p>
                  <div className="context-field">
                    <span>DISCIPLINE</span>
                    <strong>{activeCase.discipline || "Not specified"}</strong>
                  </div>
                  <div className="context-field">
                    <span>DATA POLICY</span>
                    <strong>{policyLabel(activeCase.model_data_policy)}</strong>
                  </div>
                  {activeCase.approved_cloud_providers.length > 0 && (
                    <div className="context-field">
                      <span>APPROVED PROVIDERS</span>
                      <strong>{activeCase.approved_cloud_providers.join(", ")}</strong>
                    </div>
                  )}
                </div>

                <div className="context-section">
                  <div className="context-section-title">Research constraints</div>
                  {activeCase.constraints.length > 0 ? (
                    <ul className="constraint-list">
                      {activeCase.constraints.map((constraint, index) => (
                        <li key={`${activeCase.research_id}-constraint-${index}`}>{constraint}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="muted-copy">No constraints recorded yet.</p>
                  )}
                </div>

                <div className="context-section">
                  <div className="context-section-title">Workspace readiness</div>
                  <div className="readiness-item">
                    <span className={`readiness-icon ${connected ? "readiness-good" : ""}`}>{connected ? "✓" : "!"}</span>
                    <div><strong>Backend API</strong><span>{connected ? "Connected" : "Unavailable"}</span></div>
                  </div>
                  <div className="readiness-item">
                    <span className={`readiness-icon ${modelConfigured ? "readiness-good" : ""}`}>{modelConfigured ? "✓" : "!"}</span>
                    <div><strong>Model gateway</strong><span>{modelConfigured ? "Configured" : "Not configured"}</span></div>
                  </div>
                  <div className="readiness-item">
                    <span className={`readiness-icon ${health?.execution_requires_human_approval ? "readiness-good" : ""}`}>✓</span>
                    <div><strong>Execution safeguards</strong><span>Approval-gated workflows</span></div>
                  </div>
                </div>

                <div className="context-note">
                  <span className="note-icon">i</span>
                  <p>Project records, evidence and approvals are stored by the backend. This local prototype is not yet authenticated for public multi-user use.</p>
                </div>
              </>
            ) : (
              <div className="context-empty">
                <span className="context-empty-icon">◇</span>
                <strong>No active project</strong>
                <p>Choose a project or create a new one to see its research context here.</p>
              </div>
            )}
            <PluginSlot name="project.overview" />
            <PluginSlot name="research.run.results" />
          </aside>
        </div>
        </PluginHost>
      </main>

      {createOpen && (
        <div
          className="modal-backdrop"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget && !creating) setCreateOpen(false);
          }}
        >
          <section className="create-modal" role="dialog" aria-modal="true" aria-labelledby="create-title">
            <div className="modal-topline">
              <div className="modal-icon">✳</div>
              <button
                className="modal-close"
                type="button"
                onClick={() => setCreateOpen(false)}
                disabled={creating}
                aria-label="Close dialog"
              >
                ×
              </button>
            </div>
            <div className="eyebrow">NEW WORKSPACE</div>
            <h2 id="create-title">Start a research project</h2>
            <p className="modal-description">
              Define the question first. You can add background, constraints and evidence as the investigation develops.
            </p>
            <form onSubmit={(event) => void handleCreateCase(event)}>
              <label className="form-field">
                <span>Research question <b>*</b></span>
                <textarea
                  value={newQuestion}
                  onChange={(event) => setNewQuestion(event.target.value)}
                  placeholder="What would you like to investigate?"
                  rows={3}
                  minLength={12}
                  maxLength={12_000}
                  required
                  autoFocus
                />
                <small>Use a specific question or research objective.</small>
              </label>
              <label className="form-field">
                <span>Discipline</span>
                <input
                  value={newDiscipline}
                  onChange={(event) => setNewDiscipline(event.target.value)}
                  placeholder="Biomedical research"
                  maxLength={200}
                />
              </label>
              <label className="form-field">
                <span>Background or available data</span>
                <textarea
                  value={newContext}
                  onChange={(event) => setNewContext(event.target.value)}
                  placeholder="Optional context, known findings, available datasets…"
                  rows={2}
                  maxLength={12_000}
                />
              </label>
              <label className="form-field">
                <span>Constraints <em>Optional · one per line</em></span>
                <textarea
                  value={newConstraints}
                  onChange={(event) => setNewConstraints(event.target.value)}
                  placeholder={"Species or population\nStudy period\nAvailable compute"}
                  rows={2}
                  maxLength={4_000}
                />
              </label>
              <div className="modal-footer">
                <button
                  className="secondary-button"
                  type="button"
                  onClick={() => setCreateOpen(false)}
                  disabled={creating}
                >
                  Cancel
                </button>
                <button
                  className="primary-button"
                  type="submit"
                  disabled={creating || newQuestion.trim().length < 12}
                >
                  {creating ? "Creating…" : "Create project"}
                  {!creating && <span>→</span>}
                </button>
              </div>
              {backendError && <div className="form-error" role="alert">{backendError}</div>}
            </form>
          </section>
        </div>
      )}
    </div>
  );
}

export default App;
