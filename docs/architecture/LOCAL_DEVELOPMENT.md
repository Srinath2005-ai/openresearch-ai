# Local Development and Runtime Guide

**Current scope:** local research request intake, structured plan generation, PubMed metadata search, research-case persistence, and manually curated evidence records.

## Requirements

- Python 3.11 or newer.
- uv.
- An OpenAI-compatible chat completions endpoint and a model served by that endpoint for plan generation.
- Streamlit is installed through the optional app extra.

## Install

From the repository root:

    uv sync --extra dev --extra app

## Configure the language model

Set these environment variables in the shell that will start the API:

- OPENRESEARCH_LLM_BASE_URL: endpoint base URL, for example http://localhost:11434/v1 for an accessible Ollama OpenAI-compatible endpoint.
- OPENRESEARCH_LLM_MODEL: exact model identifier exposed by that endpoint.
- OPENRESEARCH_LLM_API_KEY: optional for a local endpoint; required by many hosted providers.
- OPENRESEARCH_LLM_TIMEOUT_SECONDS: optional request timeout, default 90 seconds.

Example:

    export OPENRESEARCH_LLM_BASE_URL="http://localhost:11434/v1"
    export OPENRESEARCH_LLM_MODEL="<your-served-model-name>"
    export OPENRESEARCH_LLM_API_KEY=""

The application reads environment variables; it does not automatically load a .env file. Never place real credentials in tracked files.

## Configure PubMed metadata search

PubMed search uses NCBI E-utilities ESearch and ESummary. No API key is required for light use. Optional configuration:

- OPENRESEARCH_NCBI_EMAIL: contact email sent with E-utilities requests.
- OPENRESEARCH_NCBI_API_KEY: NCBI API key, if you have one.

The client serializes requests and spaces them by at least 0.34 seconds in this single-worker local prototype. The in-process throttle is not shared across multiple application workers. Search results contain bibliographic metadata only; they are candidates and are not saved until the user explicitly selects Save source. We do not retrieve abstracts or full text, and do not infer license or reuse rights.

## Configure local persistence

The evidence ledger uses SQLite:

- Default database path: `data/openresearch.sqlite3`.
- Override: `OPENRESEARCH_DATABASE_PATH=/path/to/openresearch.sqlite3`.
- The parent directory is created automatically.
- SQLite files are excluded from version control.

This is a single-user local prototype. Do not share its database over an untrusted network. Back it up before deleting or moving it.

## Run the API

    uv run uvicorn openresearch.api.app:app --reload --host 127.0.0.1 --port 8000

Check health:

    curl http://127.0.0.1:8000/health

The OpenAPI interface is available at http://127.0.0.1:8000/docs.

## Run the browser workspace

In a second terminal:

    export OPENRESEARCH_API_URL="http://127.0.0.1:8000"
    uv run streamlit run src/openresearch/ui/app.py

Streamlit prints the local browser URL when it starts.

## Current API capabilities

- `POST /api/v1/research/plans`: validate a question and request a structured proposed plan from the configured model.
- `GET /api/v1/literature/pubmed/search?query=...&limit=20`: search PubMed metadata; limit is 1–50 and results are not saved automatically.
- `POST /api/v1/research/cases` and `GET /api/v1/research/cases`: create/list persistent research cases.
- `POST /api/v1/research/sources` and `GET /api/v1/research/sources`: register/list bibliographic source metadata.
- `POST /api/v1/research/evidence` and `GET /api/v1/research/evidence`: create/list paraphrased claims linked to a research case and source. Evidence can be filtered by research ID, source ID, and review status.
- `POST /api/v1/research/evidence/{evidence_id}/review`: record a review decision.
- `GET /api/v1/research/evidence/{evidence_id}/reviews`: retrieve append-only review history.
- `GET /health`: report API/model/evidence-ledger/PubMed configuration status; scientific execution remains disabled.

## Evidence-ledger rules

- Register a DOI, PMID, or URL as the stable source identifier.
- Source registration stores supplied metadata only. PubMed metadata search is available, but it does not download source content or verify full-text availability or reuse rights. Crossref and other scholarly APIs are not integrated.
- Write claims as paraphrases and provide a precise locator (for example, abstract, section, figure, table, or page).
- The assessment level is provisional and requires an assessment basis whenever it is assigned.
- New claims start as `unreviewed`. Review decisions are recorded in an append-only history.
- Review status is a curation state, not a scientific truth label. The local prototype does not authenticate reviewer identity.

## Current trust and feature boundary

The current app can:
- receive a research question and validate its structure;
- search PubMed bibliographic metadata through NCBI E-utilities and display candidates for explicit user selection;
- ask the configured chat model for a structured plan;
- persist research cases in SQLite;
- register source metadata and stable identifiers;
- store paraphrased, source-located claims with study design, direction, limitations, and provisional assessment metadata;
- retain evidence review transitions.

The current app cannot:
- run a comprehensive or systematic search across all relevant scholarly databases;
- automatically save all PubMed results or verify source metadata against publisher records;
- download or index abstracts, papers, or full-text documents;
- extract claims automatically or verify that a paraphrase accurately represents the source;
- persist generated plans as a complete run record;
- execute tool calls, shell commands, docking, or molecular dynamics;
- enforce execution approvals;
- run with production authentication or multi-user isolation.

Keep the API bound to localhost. Do not expose this prototype publicly or submit sensitive, restricted, or human-subject data.

## Tests

    uv run ruff check .
    uv run ruff format --check .
    uv run pytest

A passing test suite checks implementation behaviour; it does not establish scientific validity.
