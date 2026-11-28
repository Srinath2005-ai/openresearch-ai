# OpenResearch AI

**An AI-assisted scientific research platform for evidence, reproducible analysis, and controlled scientific execution.**

OpenResearch AI is intended to help researchers turn a scientific question into an auditable research plan, retrieve and assess evidence, run approved scientific software, validate outputs, and produce reproducible reports. It is a research execution platform, not simply a chatbot.

> **Project status:** Early development. The local application now supports research planning, a persistent evidence ledger, and PubMed bibliographic metadata search. Full-text ingestion, automated claim extraction, scientific tool execution, docking, molecular dynamics, and production deployment are not yet available as an integrated product.

## Product architecture

- **Research interface:** browser-based workspace for research cases, source metadata, claim-level evidence, plans, approvals, results, and reports.
- **Backend:** FastAPI API with typed request and response models.
- **AI layer:** provider-neutral connection to an OpenAI-compatible chat endpoint. The model proposes structured research plans; it does not execute shell commands or scientific software.
- **Knowledge layer:** local SQLite evidence ledger for source metadata, paraphrased claims, uncertainty/assessment metadata, and review history. PubMed metadata search is available through NCBI E-utilities; full-text ingestion and claim extraction remain planned.
- **Scientific execution:** planned allowlisted adapters for bioinformatics, protein structure analysis, docking, molecular dynamics, and other scientific tools.
- **Validation and provenance:** validate record structure, retain source identifiers and claim locators, record review events, checksum artifacts, and preserve execution history as scientific execution is added.

## Scientific workflow

1. A researcher creates a research case with a question and scope.
2. The AI can propose a structured plan and declare assumptions, risks, missing inputs, and suggested methods.
3. A researcher searches PubMed or provides a DOI, PMID, or URL, then explicitly saves selected bibliographic metadata.
4. A researcher records a paraphrased claim, its source locator, study design, direction, provisional assessment basis, and limitations.
5. Evidence begins unreviewed. Review decisions are recorded in an append-only review history.
6. In later releases, retrieval and approved scientific tools will be integrated with validators, provenance, and reproducible reporting.

The current application implements research request intake, plan generation, a manually curated evidence ledger, and PubMed metadata search. It does **not** automatically save search results, search all scholarly databases, download abstracts/full text, extract claims with AI, execute scientific tools, or generate a validated scientific conclusion.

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

The evidence ledger uses SQLite. By default it writes to `data/openresearch.sqlite3`; override this with `OPENRESEARCH_DATABASE_PATH`. The database is local application state and is excluded from version control. Back it up before deleting or moving it. PubMed search uses NCBI E-utilities and supports optional `OPENRESEARCH_NCBI_EMAIL` and `OPENRESEARCH_NCBI_API_KEY` configuration.

The current application is for local development. It has no production authentication, multi-user tenancy, or remote worker isolation yet. Do not expose it to the public internet or submit sensitive data.

## Initial benchmark

The first benchmark investigates evidence related to OSMR biology in schizophrenia research. It tests platform capabilities and does not presume that OSMR is causal, pathogenic, or a validated therapeutic target.

## Repository guide

- project-management/ — product specification, architecture, decisions, roadmap, and progress
- src/openresearch/api/ — HTTP API boundary
- src/openresearch/contracts/ — typed request, response, and evidence contracts
- src/openresearch/llm/ — model-provider interfaces and adapters
- src/openresearch/agents/ — planning and orchestration
- src/openresearch/storage/ — local persistence adapters
- src/openresearch/tools/ and plugins/ — scientific tool SDK and adapters
- src/openresearch/validation/ — scientific input/output validation
- benchmarks/ — benchmark protocols and evaluation
- docs/ — architecture and scientific workflow documentation
- tests/ — unit, integration, security, and benchmark tests

## Evidence-ledger semantics and limitations

- PubMed search returns bibliographic metadata candidates; a researcher must explicitly save each source. Metadata-only search does not verify full-text availability or reuse rights.
- Claims must be paraphrased and include a source locator such as an abstract, section, figure, table, or page.
- Assessment levels are provisional curator judgments, not calibrated evidence grades.
- An accepted review status records that a review action was submitted; it does not establish source accuracy or scientific validity.
- Review transitions are retained as history. The local prototype does not authenticate reviewer identity.
- The database is a single-user local store with no project-level permissions or multi-user isolation.

## Operating principles

- Evidence before conclusions; distinguish observations, associations, hypotheses, and causal claims.
- Preserve raw inputs and record source, license/terms, retrieval/access date, checksum, software version, parameters, and environment.
- Models propose plans and structured requests; deterministic policy and validation control execution.
- Never expose arbitrary model-generated shell, Python, SQL, or filesystem commands.
- Require explicit approval for external side effects, costly compute, data transfer, restricted data, or destructive actions.
- Treat docking scores and predicted structures as hypotheses-generating evidence, not experimental proof.
- Check licenses and terms for every dataset, model, and scientific tool.

## Project ownership

This is a single-owner project. The repository owner makes product, scientific-scope, data-governance, approval, and release decisions. AI coding assistance can implement proposed changes, but does not replace human review or scientific responsibility.

## Contributing and licensing

Read CONTRIBUTING.md and the single-owner development model in project-management/TEAM_OWNERSHIP.md. No license has been selected yet. Until a license is added, do not assume the repository grants permission to reuse or redistribute its contents.
