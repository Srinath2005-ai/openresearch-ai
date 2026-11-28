# OpenResearch AI

**An AI-assisted scientific research platform for evidence, reproducible analysis, and controlled scientific execution.**

OpenResearch AI is intended to help researchers turn a scientific question into an auditable research plan, retrieve and assess evidence, run approved scientific software, validate outputs, and produce reproducible reports. It is a research execution platform, not simply a chatbot.

> **Project status:** Early development. The first application foundation is being implemented. Scientific execution, docking, molecular dynamics, and production deployment are not yet available as an integrated product.

## Product architecture

- **Research interface:** browser-based workspace for projects, questions, files, plans, approvals, results, and reports.
- **Backend:** FastAPI API with typed request and response models.
- **AI layer:** provider-neutral connection to an OpenAI-compatible chat endpoint. The model proposes structured research plans; it does not execute shell commands or scientific software.
- **Knowledge layer:** planned literature/document ingestion, retrieval, evidence extraction, and citation tracking.
- **Scientific execution:** planned allowlisted adapters for bioinformatics, protein structure analysis, docking, molecular dynamics, and other scientific tools.
- **Validation and provenance:** validate input/output structure, retain parameters and software versions, checksum artifacts, and record execution history.

## Scientific workflow

1. A researcher submits a question and scope.
2. The AI proposes a structured plan and declares assumptions, risks, missing inputs, and suggested tools.
3. The researcher reviews and approves consequential or expensive actions.
4. A deterministic dispatcher validates the request and launches a registered scientific workflow in a constrained worker.
5. Validators check returned outputs; process exit status alone is not scientific validation.
6. The system records inputs, versions, parameters, logs, output artifacts, and checksums.
7. The AI synthesizes validated results with traceable evidence and explicit limitations.

The initial application slice implements request intake and AI-assisted plan generation only. It does **not** yet execute scientific tools.

## Development setup

Requirements: Python 3.11+ and uv.

    uv sync --extra dev --extra app

Configure an OpenAI-compatible chat endpoint using environment variables. A local model server may expose an OpenAI-compatible API; a hosted provider can be used instead.

    export OPENRESEARCH_LLM_BASE_URL="http://localhost:11434/v1"
    export OPENRESEARCH_LLM_MODEL="<model-name-served-by-your-endpoint>"
    # Optional for local endpoints; set real secrets only in your shell/secret manager.
    export OPENRESEARCH_LLM_API_KEY=""

Start the API:

    uv run uvicorn openresearch.api.app:app --reload

In a second terminal, start the browser UI:

    uv run streamlit run src/openresearch/ui/app.py

The API health endpoint is http://127.0.0.1:8000/health; interactive API documentation is at http://127.0.0.1:8000/docs.

The current application is for local development. It has no production authentication, multi-user tenancy, or remote worker isolation yet. Do not expose it to the public internet or submit sensitive data.

## Initial benchmark

The first benchmark investigates evidence related to OSMR biology in schizophrenia research. It tests platform capabilities and does not presume that OSMR is causal, pathogenic, or a validated therapeutic target.

## Repository guide

- project-management/ — product specification, architecture, decisions, roadmap, and progress
- src/openresearch/api/ — HTTP API boundary
- src/openresearch/llm/ — model-provider interfaces and adapters
- src/openresearch/agents/ — planning and orchestration
- src/openresearch/tools/ and plugins/ — scientific tool SDK and adapters
- src/openresearch/validation/ — scientific input/output validation
- benchmarks/ — benchmark protocols and evaluation
- docs/ — architecture and scientific workflow documentation
- tests/ — unit, integration, security, and benchmark tests

## Operating principles

- Evidence before conclusions; distinguish observations, associations, hypotheses, and causal claims.
- Preserve raw inputs and record source, license, retrieval/access date, checksum, software version, parameters, and environment.
- Models propose plans and structured requests; deterministic policy and validation control execution.
- Never expose arbitrary model-generated shell, Python, SQL, or filesystem commands.
- Require explicit approval for external side effects, costly compute, data transfer, restricted data, or destructive actions.
- Treat docking scores and predicted structures as hypotheses-generating evidence, not experimental proof.
- Check licenses and terms for every dataset, model, and scientific tool.

## Project ownership

This is a single-owner project. The repository owner makes product, scientific-scope, data-governance, approval, and release decisions. AI coding assistance can implement proposed changes, but does not replace human review or scientific responsibility.

## Contributing and licensing

Read CONTRIBUTING.md and the single-owner development model in project-management/TEAM_OWNERSHIP.md. No license has been selected yet. Until a license is added, do not assume the repository grants permission to reuse or redistribute its contents.
