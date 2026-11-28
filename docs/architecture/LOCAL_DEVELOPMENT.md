# Local Development and Runtime Guide

**Current scope:** local research request intake and structured plan generation.

## Requirements

- Python 3.11 or newer.
- uv.
- An OpenAI-compatible chat completions endpoint and a model served by that endpoint.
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

## Current trust and feature boundary

The current app can:
- receive a research question;
- validate the request;
- send it to the configured chat model;
- validate the model response against a strict ResearchPlan schema;
- display the proposed plan, assumptions, risks, limitations, and open questions.

The current app cannot:
- persist research projects or uploaded files;
- retrieve papers or provide claim-level citations;
- execute tool calls, shell commands, docking, or molecular dynamics;
- enforce approval for actual scientific execution;
- run with production authentication or multi-user isolation.

Keep the API bound to localhost. Do not expose this prototype publicly or submit sensitive, restricted, or human-subject data.

## Tests

    uv run ruff check .
    uv run ruff format --check .
    uv run pytest

A passing test suite checks implementation behaviour; it does not establish scientific validity.
