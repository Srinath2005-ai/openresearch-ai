# Local Development and Runtime Guide

This guide describes the current single-user research workflow prototype. It includes a Streamlit browser workspace, FastAPI API, SQLite persistence, public scientific metadata clients, optional omics dependencies, optional voice services and optional Docker-backed docking.

## Requirements

- Python 3.11 or newer.
- uv.
- A compatible chat completions endpoint and a served model for planning and conversation.
- Streamlit for the browser UI.
- Optional: speech endpoint for microphone transcription and spoken replies.
- Optional: pandas/NumPy/PyDESeq2/GSEApy/Matplotlib for omics and pathway analysis.
- Optional: Docker plus a pinned AutoDock Vina image for docking.

## Install

    uv sync --extra dev --extra app --extra omics

The `omics` extra installs the optional analysis stack. Without it, the API can still run, but DESeq2/pathway actions will report missing optional dependencies.

## Configure the chat model

Set environment variables in the shell that will start FastAPI:

- `OPENRESEARCH_LLM_BASE_URL`: OpenAI-compatible API base URL, e.g. `http://localhost:11434/v1` for an accessible local Ollama-compatible endpoint.
- `OPENRESEARCH_LLM_MODEL`: exact served model identifier.
- `OPENRESEARCH_LLM_API_KEY`: optional for local endpoints; often required for hosted providers.
- `OPENRESEARCH_LLM_TIMEOUT_SECONDS`: optional request timeout, default 90 seconds.

Example:

    export OPENRESEARCH_LLM_BASE_URL="http://localhost:11434/v1"
    export OPENRESEARCH_LLM_MODEL="<served-model-name>"
    export OPENRESEARCH_LLM_API_KEY=""

The application reads exported environment variables; it does not automatically load a `.env` file. Never commit real credentials.

## Configure literature/dataset services

PubMed and GEO use NCBI E-utilities. Optional settings:

- `OPENRESEARCH_NCBI_EMAIL`: contact email supplied to NCBI.
- `OPENRESEARCH_NCBI_API_KEY`: NCBI API key, if available.

The clients bound result counts and use a single-process request throttle. These controls are for the local single-worker prototype, not distributed rate limiting. PubMed search and GEO search results are candidates; researchers must inspect and select sources/datasets. PubMed abstracts may be retrieved, but full-text PDFs are not downloaded or indexed.

GEO Series Matrix download preserves a SHA-256 checksum and source URL. Inspection reports file structure and integer-like values; it cannot establish whether data are raw counts or normalized. Check GEO processing metadata and original study methods before choosing an analysis.

## Configure voice

Voice is turn-based: browser recording → backend speech-to-text → conversational assistant → optional text-to-speech audio response. It is not a continuous streaming voice session.

The backend requires an OpenAI-compatible provider implementing `/audio/transcriptions` and `/audio/speech`:

- `OPENRESEARCH_AUDIO_BASE_URL`: e.g. `https://api.openai.com/v1`.
- `OPENRESEARCH_AUDIO_API_KEY`: audio-provider key; falls back to `OPENRESEARCH_LLM_API_KEY` when empty.
- `OPENRESEARCH_STT_MODEL`: defaults to `whisper-1`.
- `OPENRESEARCH_TTS_MODEL`: defaults to `tts-1`.
- `OPENRESEARCH_TTS_VOICE`: defaults to `alloy`.
- `OPENRESEARCH_AUDIO_TIMEOUT_SECONDS`: defaults to 90 seconds.

The browser UI shows whether voice is configured. Without a speech provider, text chat and research workflows remain available but microphone submission and spoken replies are disabled. Audio and speech content are sent to the configured provider; evaluate its privacy and retention terms before submitting sensitive research data.

## Configure AutoDock Vina

Set `OPENRESEARCH_VINA_DOCKER_IMAGE` to a Docker image reference pinned by digest, for example the structural shape `registry.example/vina:version@sha256:<64-lowercase-hex>`. The placeholder is not an actual usable image. The executor rejects unpinned tags.

Docker must be installed and running. The image must provide the `vina` executable. The container uses no network, read-only root filesystem, dropped Linux capabilities, no-new-privileges, process/memory/CPU limits and read-only input mounts. Prepared receptor and ligand PDBQT files are required; the application does not prepare them.

## Persistence and artifacts

- SQLite default: `data/openresearch.sqlite3`; override with `OPENRESEARCH_DATABASE_PATH`.
- Artifact workspace default: `artifacts/`; override with `OPENRESEARCH_ARTIFACT_ROOT`.
- Both are excluded from version control. Back up them explicitly; the application does not yet provide automated backup or restore.

The run store captures plan snapshots, step statuses, approval decisions, events, output manifests and artifact references. Artifacts include size, media type, SHA-256 and provenance metadata. An operation-bound approval is required for the five supported execution operations.

## Run the application

Start the API on localhost:

    uv run uvicorn openresearch.api.app:app --reload --host 127.0.0.1 --port 8000

In another terminal:

    export OPENRESEARCH_API_URL="http://127.0.0.1:8000"
    uv run streamlit run src/openresearch/ui/app.py

Open the local Streamlit URL printed in the terminal. API health and interactive endpoint documentation:

- http://127.0.0.1:8000/health
- http://127.0.0.1:8000/docs

Do not bind this prototype to a public interface or expose it via the domain yet. Production authentication, authorization, tenant isolation, secret management, HTTPS reverse proxy, resource quotas and operational monitoring are not complete.

## Supported API/workflow capabilities

- Research case and conversation creation, message history, chat, speech transcription and speech synthesis.
- Structured model-generated plans and persistent research runs.
- PubMed search and abstract retrieval.
- GEO Series search, approval-gated Series Matrix download and inspection.
- UniProt protein search and AlphaFold prediction lookup/download.
- Approval-gated PyDESeq2 differential expression from uploaded raw count matrix and sample metadata.
- Approval-gated Enrichr pathway enrichment, with a separate explicit external-transfer flag.
- Approval-gated AutoDock Vina execution from prepared PDBQT inputs.
- Evidence/source curation, review history and Markdown report generation.
- Run event/artifact inspection and artifact download scoped to a run.

## Scientific interpretation boundaries

- Search results are candidates, not evidence grades.
- PubMed abstract retrieval is not a full-text evidence review.
- GEO Series Matrix inspection cannot prove that a matrix contains raw integer counts.
- Differential expression requires a valid experimental design and appropriate count data.
- Enrichr transmits identifiers externally; ensure data policy and background gene set are appropriate.
- AlphaFold structures are predicted, not experimental structures. Detailed pLDDT/PAE/domain assessment remains a separate scientific review.
- Vina needs prepared PDBQT inputs and a justified binding-site grid. Its score is not an experimental affinity.
- A completed execution step is technical status, not proof of biological causality or clinical efficacy.
- The report generator is a transparent template from saved state and artifacts; it is not a peer-reviewed manuscript or independent scientific validation.

## Run tests

    uv run ruff check .
    uv run ruff format --check .
    uv run pytest

Tests use mocks and local fixtures for external providers. Passing tests validate software behaviour, not the scientific truth of a particular OSMR hypothesis.
