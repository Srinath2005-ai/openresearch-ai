# OpenResearch AI

**A conversational, evidence-grounded scientific research workspace with approval-gated computational workflows.**

OpenResearch AI is intended to help researchers turn a scientific question into a traceable investigation: plan the work, search literature and public data, run selected analyses and scientific software, evaluate the outputs, and produce a reproducible report. The product is more than a chat interface, but chat is the primary way the researcher can discuss the work.

> **Project status:** Research workflow prototype. The current branch contains connected UI/API workflows for PubMed literature retrieval, GEO dataset discovery/download/inspection, differential expression and pathway analysis, UniProt/AlphaFold structure retrieval, optional AutoDock Vina execution, persistent approvals/run history/artifacts, report generation, and text/turn-based voice conversation. This is not yet a validated autonomous researcher or a production deployment.

> **Target direction:** OpenResearch AI is evolving toward a disease-agnostic, study-design-aware research landscape engine. The target is to discover relevant work across declared scholarly sources, read legally accessible full text, extract source-located study evidence, compare findings, and report what was performed, explicitly not performed, not reported, inaccessible, or not found in the reviewed corpus. This is a roadmap capability, not a claim about the current implementation. See the [Universal Research Engine specification](project-management/UNIVERSAL_RESEARCH_ENGINE.md).

> **Adopted product roadmap:** biomedical-first scope across diseases and study types, React + TypeScript as the primary UI, and hybrid cloud/local model infrastructure. The initial React case-and-chat vertical slice is committed under `frontend/`; it still requires local typecheck, production build, and browser validation. The existing Streamlit UI remains available during migration. See the [nine-phase delivery roadmap](project-management/INTEGRATION_PLAN.md) and [ADR 0004](project-management/decisions/0004-nine-phase-react-biomedical-hybrid-roadmap.md).

## What the current application can do

### Research planning and conversation
- Create persistent research cases with a question, discipline, context and constraints.
- Generate a schema-validated proposed research plan through an OpenAI-compatible chat model.
- Save the plan as a run with step states, approval decisions, events and output manifests.
- Chat with a research assistant in the selected case. Its prompt context includes saved evidence, recent run statuses, step outcomes and artifact checksums.
- Use typed chat or record a voice turn. A configured speech provider transcribes the recording, the assistant responds, and optional text-to-speech reads the answer aloud.

**Voice is turn-based, not continuous full-duplex audio:** record → transcribe → send → hear the response. Voice requires an OpenAI-compatible speech-to-text/text-to-speech endpoint. Text chat remains available without speech configuration.

### Literature and evidence
- Search PubMed using NCBI E-utilities and retrieve bibliographic metadata.
- Fetch the abstract for a selected PubMed record.
- Explicitly save source metadata to a case's evidence workflow.
- Curate paraphrased claims with a source locator, claim type, direction, study design and limitations.
- Record review decisions as an append-only history.

The platform does not automatically extract or verify scientific claims from papers. The reviewer must check the source and record the relevant claim.

### Public datasets and transcriptomics
- Search NCBI GEO for Series metadata.
- Download a selected Series Matrix to the private run workspace after approval.
- Inspect the downloaded compressed Series Matrix and save a structural inspection artifact.
- Run PyDESeq2 differential expression on researcher-supplied raw non-negative integer counts plus sample metadata, with explicit condition/reference levels and recorded parameters.
- Run gene-set over-representation through Enrichr/GSEApy after both persisted run approval and explicit approval to send gene identifiers to the external service.

**Important:** GEO Series Matrix files often contain processed/normalized expression values. The application does not assume that they are raw counts. Its inspection is a structural/heuristic check, not proof that integer-like data are raw counts. DESeq2 requires a defensible raw-count input and experimental design. This release does not provide a full FASTQ-to-count RNA-seq pipeline.

### Protein sequence, structure and docking
- Search UniProt for a gene symbol and organism, and inspect the returned sequence record.
- Look up AlphaFold prediction metadata and download a PDB/mmCIF coordinate file into the run workspace after approval.
- Run AutoDock Vina in a pinned Docker image, provided that Docker is available, the image is pinned by SHA-256 digest, and the researcher supplies prepared receptor/ligand PDBQT files plus a justified binding-site grid.

The platform does not prepare receptors or ligands, automatically identify binding sites, or establish that docking is appropriate. Predicted structures and Vina scores are hypothesis-generating outputs—not experimental binding validation, affinity measurements, target engagement, or evidence of therapeutic efficacy.

### Orchestration and reports
- Persist runs, typed execution operations, step states, approvals and append-only events.
- Each supported execution endpoint checks that the approved step is bound to the operation being invoked.
- Store output artifacts in a private workspace with SHA-256 checksums and provenance metadata.
- Generate a Markdown report from the saved plan, step status, evidence records, sources, events and artifact manifest.

The current chat agent does not autonomously call scientific tools. The researcher uses explicit workflow controls, reviews the operation, and approves each gated step before execution. The report is a transparent template synthesis, not an automatically validated scientific paper; figures and data artifacts are saved separately and linked in the artifact manifest.

## Current feature boundaries

- Literature retrieval is currently PubMed-focused, not a comprehensive search across all scholarly databases.
- Abstract retrieval is not full-text download or full-text RAG.
- Evidence claims are manually curated; claim extraction and source-faithfulness verification are not implemented.
- GEO discovery covers Series metadata and Series Matrix download/inspection; it is not a general-purpose dataset ingestion framework.
- Differential expression expects raw integer counts and sample metadata. It does not make processed GEO values suitable for DESeq2.
- AlphaFold integration retrieves prediction metadata and coordinates; detailed structural confidence analysis and ligand/receptor preparation remain future work.
- Docking requires prepared PDBQT files and a pinned Docker image. It is optional and must be scientifically justified.
- The conversational agent is grounded in persisted case state but does not itself launch operations from free-form chat.
- Voice is provider-configured and turn-based. It is not real-time streaming voice.
- Every `/api/` route requires an established principal. The local development identity is enabled only by explicit server configuration and loopback-only API enforcement. Conversation access, evidence amendments/reviews, reports, artifacts and research runs enforce project/workspace scope. Bibliographic source metadata remains a shared catalogue; external search endpoints are identity-gated but are not a substitute for project-specific research records. Do not treat the application as production multi-user ready.
- No OSMR benchmark conclusion has been established by the existence of these software workflows. Scientific validity still requires actual runs, reviewed inputs, and independent interpretation.

## Development setup

Requirements: Python 3.11+ and uv for the backend; Node.js 20.19+ or 22.12+ and npm 10+ for the React frontend.

Install the application, UI, development, and optional omics dependencies:

    uv sync --extra dev --extra app --extra omics

Configure a local OpenAI-compatible chat model in the shell that starts the API:

    export OPENRESEARCH_LOCAL_LLM_BASE_URL="http://localhost:11434/v1"
    export OPENRESEARCH_LOCAL_LLM_MODEL="<model-name-served-by-your-endpoint>"
    export OPENRESEARCH_LOCAL_LLM_TASKS="quick_chat"
    export OPENRESEARCH_DEFAULT_MODEL_DATA_POLICY="local_only"
    export OPENRESEARCH_DEV_IDENTITY_ENABLED="true"
    export OPENRESEARCH_DEV_IDENTITY_SUBJECT="local-development-user"
    export OPENRESEARCH_DEV_IDENTITY_NAME="Local development"
    export OPENRESEARCH_ENABLED_PLUGINS="openresearch.literature-search,openresearch.protein-analysis,openresearch.transcriptomics,openresearch.report-generation,openresearch.molecular-docking"

The development identity and plugin allowlist are server-side settings. Also create
`frontend/.env.local` with `VITE_OPENRESEARCH_LOCAL_DEV_IDENTITY=true`. The development
identity is fixed by the server, does not accept identity headers, and is restricted to
loopback clients. The five plugins are enabled only because their IDs are explicitly
allowlisted; a missing external service or optional runtime is still reported as unavailable.

The normal CI suite executes PyDESeq2 on a deterministic synthetic count matrix and
exercises each plugin API with controlled provider fixtures. To verify live public providers,
manually run **Actions → Live Scientific Provider Smoke Tests**. That workflow makes real
PubMed, GEO, UniProt, AlphaFold structure-download, and Enrichr requests. It is deliberately
separate from normal CI because public services can rate-limit or become unavailable.
Real AutoDock Vina execution is not part of that live workflow: it requires a locally
available digest-pinned Docker image and prepared receptor/ligand PDBQT inputs.

For a cloud provider, configure `OPENRESEARCH_CLOUD_LLM_BASE_URL`, `OPENRESEARCH_CLOUD_LLM_MODEL`, and its API key in your local environment or secret manager. Cloud use is disabled until configured and permitted by the research-case data policy. Use the exact endpoint/model identifier exposed by the provider. Never commit provider credentials.

The older `OPENRESEARCH_LLM_BASE_URL` and `OPENRESEARCH_LLM_MODEL` variables remain supported for compatibility; the explicit local/cloud variables are preferred.

#
## Local development identity and API boundary

The scientific-development branch uses one server-configured development identity. Enable it explicitly in the backend environment:

    OPENRESEARCH_DEV_IDENTITY_ENABLED=true
    OPENRESEARCH_DEV_IDENTITY_SUBJECT=local-development-user
    OPENRESEARCH_DEV_IDENTITY_NAME=Local development

In `frontend/.env.local`, set:

    VITE_OPENRESEARCH_LOCAL_DEV_IDENTITY=true

The backend provisions this fixed identity and its personal workspace from server configuration. The browser does not submit a user ID, role, workspace membership, or project owner. The API rejects non-loopback clients while development identity mode is enabled; run FastAPI and Vite bound to `127.0.0.1`. Do not expose this mode through a tunnel, reverse proxy, LAN interface, or public deployment.

New research cases are explicitly mapped to the configured identity's workspace. Existing cases without a workspace mapping remain inaccessible through workspace-scoped plugin/run routes until deliberately migrated. Select only test projects for scientific integration testing.

The identity, workspace, project-scope, authorization, and optional OIDC verifier interfaces remain in the backend. External identity-provider login, realm setup, browser OIDC flow, and production identity integration are deferred. The local development identity is a convenience for a single trusted developer, not authentication and not production multi-user security.

## Enable microphone input and spoken replies

Set a speech provider that implements OpenAI-compatible `/audio/transcriptions` and `/audio/speech` endpoints. For example, with the OpenAI API:

    export OPENRESEARCH_AUDIO_BASE_URL="https://api.openai.com/v1"
    export OPENRESEARCH_AUDIO_API_KEY="<your-audio-provider-key>"
    export OPENRESEARCH_STT_MODEL="whisper-1"
    export OPENRESEARCH_TTS_MODEL="tts-1"
    export OPENRESEARCH_TTS_VOICE="alloy"

The speech key may be separate from the chat key. If `OPENRESEARCH_AUDIO_API_KEY` is unset, the voice adapter falls back to `OPENRESEARCH_LLM_API_KEY`. Audio recordings and speech text are sent to the configured speech provider; choose a provider and data policy appropriate for your research data. Voice controls become active when the backend reports voice services configured.

### Enable AutoDock Vina

Docker must be installed and running. Configure `OPENRESEARCH_VINA_DOCKER_IMAGE` with an image reference pinned by a SHA-256 digest. The executor rejects unpinned tags. The selected image must contain a compatible `vina` executable. Receptor and ligand preparation are outside the current application and must be completed and reviewed before uploading PDBQT inputs.

### Run locally

Start the API:

    uv run uvicorn openresearch.api.app:app --reload --host 127.0.0.1 --port 8000

In a second terminal, start the primary React browser UI:

    node --version
    npm --version
    cd frontend
    npm install
    npm run dev

Open http://127.0.0.1:5173. Vite proxies `/api/*` and `/health` to the FastAPI backend on port 8000, so no broad CORS configuration is needed.

The existing Streamlit UI remains available as a legacy/alternate interface during the React migration. To run it in another terminal:

    uv run streamlit run src/openresearch/ui/app.py

Run frontend checks from `frontend/` with `npm run typecheck` and `npm run build`. The API health endpoint is http://127.0.0.1:8000/health and the interactive API documentation is http://127.0.0.1:8000/docs.

The app reads exported environment variables; it does not automatically load a `.env` file. `.env.example` is a reference only. The SQLite database defaults to `data/openresearch.sqlite3`; artifacts default to `artifacts/`. Both are local state and must be backed up deliberately.

## Trust, privacy and safety

- Keep the API bound to localhost. Do not expose the current prototype to the public internet.
- The local development identity is not production authentication. Persisted owner approvals are workflow-state controls, not user identity verification. Keep the API bound to localhost.
- Models propose plans and answer questions; deterministic execution endpoints call only fixed, validated operations. No arbitrary model-generated shell commands are executed.
- The GEO and UniProt/AlphaFold requests access external services. Enrichr transmits gene identifiers externally and requires explicit additional approval.
- Chat prompts send conversation content and selected-case context to the configured chat model provider. Voice recordings/transcriptions are sent to the configured speech provider.
- Evidence review status is a curation state, not a scientific truth label.
- Preserve original inputs and check artifacts, source identifiers, license/terms, checksums, versions, parameters and limitations before publication or reuse.

## Initial benchmark: OSMR

The initial benchmark asks whether available literature and public datasets support specific OSMR-related hypotheses in schizophrenia research. It must not presume that OSMR is causal, pathogenic or therapeutically validated. Association is not causation; predicted structures and docking scores are not experimental proof. A benchmark result must be based on real runs and independently reviewed evidence, not on the existence of a feature.

## Repository guide

- `project-management/` — product specification, architecture, decisions, roadmap and progress
- `src/openresearch/api/` — FastAPI application and HTTP contracts
- `src/openresearch/agents/` — research planning and conversational assistant
- `src/openresearch/contracts/` — typed research, dataset, execution and evidence schemas
- `src/openresearch/literature/` — PubMed client
- `src/openresearch/datasets/` — GEO client and Series Matrix inspection
- `src/openresearch/omics/` — PyDESeq2 and pathway-analysis adapters
- `src/openresearch/structure/` — UniProt and AlphaFold integration
- `src/openresearch/docking/` — constrained AutoDock Vina executor
- `src/openresearch/storage/` — evidence, execution and artifact persistence
- `src/openresearch/reports/` — reproducible Markdown report generator
- `src/openresearch/voice/` — speech-to-text/text-to-speech adapter
- `frontend/` — primary React + TypeScript + Vite workspace UI
- `src/openresearch/ui/` — Streamlit research workspace retained during migration
- `tests/` — unit and API integration tests

## Licensing

No license has been selected yet. Until a license is added, do not assume the repository grants permission to reuse or redistribute its contents.
