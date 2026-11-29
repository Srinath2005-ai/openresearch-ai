# Model gateway

All application chat and planning model calls are routed through
`HybridModelGateway`. Provider adapters remain OpenAI-compatible chat-completions
clients; services do not contain provider URLs or provider-specific SDK logic.

## Providers

Configure a local endpoint (for example, Ollama) with:

- `OPENRESEARCH_LOCAL_LLM_BASE_URL`
- `OPENRESEARCH_LOCAL_LLM_MODEL`
- `OPENRESEARCH_LOCAL_LLM_API_KEY` (optional)
- `OPENRESEARCH_LOCAL_LLM_TIMEOUT_SECONDS` (defaults to 90)
- `OPENRESEARCH_LOCAL_LLM_TASKS` (defaults to `quick_chat`)

Configure a cloud endpoint with:

- `OPENRESEARCH_CLOUD_LLM_BASE_URL`
- `OPENRESEARCH_CLOUD_LLM_MODEL`
- `OPENRESEARCH_CLOUD_LLM_API_KEY`
- `OPENRESEARCH_CLOUD_LLM_TIMEOUT_SECONDS` (defaults to 90)

Both providers use the OpenAI-compatible `/chat/completions` API. Structured planning
requires JSON response-format support. The current adapter does not implement embedding
requests or vendor-specific tool calling.

Legacy `OPENRESEARCH_LLM_BASE_URL` and `OPENRESEARCH_LLM_MODEL` remain supported for
a single endpoint. Loopback URLs are classified as local; other URLs are treated as cloud.

## Tasks and capability declarations

The gateway separates `quick_chat`, `structured_planning`, `evidence_synthesis`,
and `embeddings`. A provider is only selected for a task it is configured to support.
Local models default to quick chat only. Add other tasks to
`OPENRESEARCH_LOCAL_LLM_TASKS` only after evaluating the selected model on that task.
Embeddings are not available through the current chat-completions adapter.

## Data policies

- `local_only`: project prompts and context are sent only to local providers.
- `hybrid_approved`: local providers are eligible; cloud providers must appear in the
  trusted request context's explicit provider allowlist.
- `cloud_allowed`: cloud and local providers are eligible; complex tasks prefer cloud.

Each research case persists a `model_data_policy` and cloud-provider allowlist. New cases
default to `local_only`. The server operator may set
`OPENRESEARCH_DEFAULT_MODEL_DATA_POLICY` to `hybrid_approved` or `cloud_allowed`
to seed newly created cases in a controlled local development instance.
`OPENRESEARCH_APPROVED_CLOUD_PROVIDERS` is a comma-separated server-side allowlist
used when seeding `hybrid_approved` cases. Startup rejects this allowlist when the
default policy is not `hybrid_approved`. Existing cases retain their saved policy.

The policy is loaded from the selected case for planning and conversation. The public
case-create request cannot submit or override it. The storage policy setter is internal
and must only be called after workspace-owner authorization. There is deliberately no
unauthenticated policy-edit endpoint yet.

**Current boundary:** a trusted owner-facing policy management flow still depends on
Phase 1 authentication and workspace-scoped authorization. Until then, the environment
setting seeds all newly created cases on this local application instance; do not expose
the unauthenticated prototype publicly.

## Routing, fallback, and audit

The gateway filters providers by task and data policy before prompt transmission. It
rechecks policy immediately before each fallback attempt, so a local failure never
permits a cloud fallback under `local_only`. Streaming fallback is allowed only before
the first token is emitted; once a partial answer is visible, the gateway stops rather
than silently switching models mid-answer.

Each provider attempt emits provider ID, model, task, data policy, routing reason,
outcome, latency, and error class to the application logger and optional audit callback.
Token usage and cost remain null unless a provider adapter exposes them; the current
adapter does not yet persist provider usage details.

## Streaming

The adapter supports OpenAI-compatible Server-Sent Events. The API exposes
`POST /api/v1/conversations/{conversation_id}/messages/stream`; it persists the user
message before generation and persists the assistant message only after a complete
successful stream. A disconnected client cancels the request and closes the upstream
stream. The Streamlit chat consumes token events as they arrive.

## Safety limits

The adapter returns text only and validates structured planning output against a
Pydantic schema. It does not expose shell execution, arbitrary tool-calling, SQL, or
filesystem access to a model. A large local model or a provider-compatible endpoint is
not automatically scientifically capable; evaluate each task before enabling it.
