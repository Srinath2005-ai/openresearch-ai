# LLM subsystem

The first implementation is a provider-neutral StructuredChatModel protocol with an OpenAI-compatible chat completions adapter.

## Configuration

- OPENRESEARCH_LLM_BASE_URL
- OPENRESEARCH_LLM_MODEL
- OPENRESEARCH_LLM_API_KEY (optional for local endpoints)
- OPENRESEARCH_LLM_TIMEOUT_SECONDS (defaults to 90)

The adapter returns text only and validates the response against a supplied Pydantic model. It does not enable provider tool-calling, execute commands, or access scientific tools.

The configured endpoint may be a local model server with an OpenAI-compatible API or a hosted provider. Keep credentials in environment variables or a secret manager. Never commit keys.

## Current limitation

This is not model training, fine-tuning, RAG, or multi-provider routing yet. Those should be added only with tests and evaluation criteria.
