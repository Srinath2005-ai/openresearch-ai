# Project Owner — Development Progress

**Last updated:** 2026-11-29  
**Operating model:** Single owner; all workstreams are managed in one repository and sequenced through focused branches.  
**Current application branch:** `feat/hybrid-supervised-multiuser-architecture`  
**Integration PR:** #6 — open, draft, unmerged.

## Product target

OpenResearch AI is intended to help a researcher investigate a scientific question through literature and dataset retrieval, validated analyses, structural workflows where justified, explicit approvals, traceable outputs, and reproducible reporting. The product should be conversational, with text and voice interaction. It must distinguish an actual executed result from a model-generated suggestion.

The current branch implements a connected research-workflow prototype spanning all seven planned areas. It is not yet a fully autonomous scientific researcher or a production deployment.

## Implemented workflow coverage

### 1. Literature research and evidence
- PubMed E-utilities search (ESearch/ESummary) returns bounded bibliographic metadata candidates.
- A researcher explicitly saves selected sources to the evidence ledger.
- PubMed abstract retrieval is available for selected records.
- Source-linked evidence records capture paraphrased claims, locators, claim type, direction, study design, population/model, assessment rationale, and limitations.
- Evidence begins unreviewed; review transitions are preserved in append-only history.

**Boundary:** PubMed-focused retrieval is not a comprehensive/systematic multi-database review. No publisher PDF/full-text ingestion or full-text RAG is implemented. Claim extraction and source-faithfulness verification remain human-curated.

### 2. Public dataset discovery and inspection
- NCBI GEO Series metadata search.
- Approval-gated GEO Series Matrix download to the private run workspace.
- SHA-256 checksum and provenance registration.
- Bounded streaming inspection of the compressed Series Matrix, including sample/feature counts, missing/nonnumeric values, and integer-like cell heuristics.

**Boundary:** This is not a general dataset catalog or an end-to-end FASTQ/SRA processing pipeline. GEO Series Matrix files may be normalized/processed values. An integer-like matrix does not prove raw counts.

### 3. Transcriptomics and pathways
- PyDESeq2 workflow accepts researcher-uploaded raw non-negative integer count matrices and sample metadata, with explicit condition/reference levels, alpha, and CPU settings.
- Gene-set over-representation can be run through GSEApy/Enrichr with a researcher-selected library.
- External transfer to Enrichr requires a separate explicit approval flag.
- Result artifacts are checksummed and linked to the run.

**Boundary:** The current implementation does not transform raw FASTQ/SRA data into counts. It rejects unsuitable processed values rather than assuming they are raw counts. Enrichr sends selected gene identifiers to an external service.

### 4. Protein sequence and structural biology
- UniProt gene/taxon search with sequence records.
- AlphaFold prediction metadata lookup and approval-gated PDB/mmCIF coordinate download.
- Structure files are stored as checksummed run artifacts.

**Boundary:** This does not provide a complete structure-quality review. Detailed pLDDT/PAE/domain assessment, experimental structure comparison, protein preparation, and binding-site validation are not yet implemented. AlphaFold models are predictions, not experimental structures.

### 5. Molecular docking
- Optional AutoDock Vina executor in Docker.
- Requires a digest-pinned image, prepared receptor and ligand PDBQT inputs, a binding-site grid, parameters, and an approval-gated run.
- Docker execution is configured with no network, read-only root, dropped capabilities, resource limits, and recorded outputs.

**Boundary:** The app does not prepare receptors/ligands, infer a defensible binding site, or validate poses/interactions automatically. Docking is optional and must be scientifically justified. A Vina score is not an experimental binding affinity or proof of target engagement/efficacy. Molecular dynamics and GNINA are not implemented.

### 6. Orchestration, approvals, and conversation
- Persistent research cases, run/step state, plan snapshots, approval decisions, events, output manifests, and artifact references in SQLite.
- Five supported scientific execution operations are typed in the plan step and persisted.
- Every scientific execution endpoint checks that the approved step is bound to that exact operation type. A regression test rejects reuse of a DE approval for a GEO download route.
- A case-linked conversational assistant stores message history and receives a bounded snapshot of saved evidence, source identifiers, recent runs, step statuses, and artifact checksums.
- Chat instructions explicitly distinguish persisted curator data from verified science and do not allow free-form chat messages to launch scientific tools.
- The Streamlit workspace has interactive tabs/forms for research planning, literature/dataset workflows, transcriptomics, protein/docking, evidence, run status, approvals, artifacts, and report downloads.

**Boundary:** This is supervised, researcher-directed orchestration, not an autonomous agent loop. The chat agent can discuss the case state but does not itself call tool executors; users use explicit workflow controls. Approval is bound to an operation type, but is not yet cryptographically bound to the exact uploaded input bytes and full parameter set. The SQLite approval store is not user-identity authentication.

### 7. Reproducible report generation
- Generates a Markdown report from saved research question, plan, step states, approvals, source/evidence records, event history, and artifact manifest.
- Registers the report as an artifact with size, media type, SHA-256 checksum, and provenance metadata.
- Artifacts can be downloaded through run-scoped endpoints.

**Boundary:** This is a transparent template report, not a peer-reviewed manuscript or an independent scientific interpretation. It does not yet create a polished figure-rich report with figures embedded inline or a publication-ready DOCX/PDF.

## Interactive UI and voice

- Streamlit is the current browser UI; it includes interactive forms, tabs, buttons, chat input, approval controls, uploads, status displays, and artifact downloads.
- Text chat is persistent and scoped to the selected research case.
- Microphone input uses the browser audio recorder. The backend transcribes the recording, submits the transcription to the assistant, and can synthesize the assistant reply for playback.
- Voice messages are saved with a `voice_transcription` modality.
- Voice uses a configured OpenAI-compatible speech-to-text/text-to-speech provider. Set `OPENRESEARCH_AUDIO_BASE_URL`, speech key, STT/TTS model, and voice settings as documented in `.env.example`.
- The voice interaction is turn-based: record → transcribe → assistant response → optional spoken playback. It is not continuous, real-time, full-duplex voice. Text chat works without speech configuration.

**Validation boundary:** Voice adapter and FastAPI transcription/speech endpoints have automated tests. The Streamlit workspace has passed lint/format checks but has not yet been manually smoke-tested in a browser. No live chat model or speech provider call was performed in CI.

## Validation

- Latest verified GitHub Actions CI run: **#188**.
- Tested head: `e1e55dfc4c7887fd5290351062b11056048d55fa`.
- Ruff lint: passed.
- Ruff formatting: passed.
- pytest: **63 passed**.
- Provider integrations use mocked HTTP transports in tests. CI does not call live PubMed, GEO, UniProt, AlphaFold, Enrichr, hosted LLM, speech provider, or Docker Vina.

## Deployment and operations boundary

- Local single-user prototype.
- No production authentication/authorization, user/tenant isolation, rate limiting for a multi-worker deployment, remote database, automated backup/restore, or operational monitoring.
- Do not expose the current app/API publicly or point `app.synometix.in`/ `api.synometix.in` at it yet.
- Heavy compute requires a separate Linux worker/server; the user's laptop is not the intended host for large transcriptomics or docking workloads.
- Existing GoDaddy root website should remain untouched.

## Previous repository work

- Draft PRs #1–#5 remain open, unmerged, and untouched.
- They contain earlier scientific SDK, FASTA, omics, 10x MEX, and exploratory OSMR benchmark work. Those branches must be reviewed and deliberately integrated before their code is considered part of this application.

## Next milestones

1. Manually smoke-test the Streamlit UI and voice flow with a configured speech provider; fix any interaction defects.
2. Build a reproducible OSMR benchmark: freeze the evidence cutoff, search strings, retrieval date, inclusion/exclusion criteria, and screening log.
3. Run a real GEO-to-analysis case only after selecting a dataset with appropriate raw count inputs and metadata; document why a dataset is suitable.
4. Add structural confidence assessment and validated protein/ligand preparation before attempting docking.
5. Bind approvals to exact input checksums and parameter manifests, not only the operation type.
6. Improve report rendering with figures, tables, methods, citations, and machine-readable run manifests.
7. Add production security, authentication, remote compute workers, backup/restore, and deployment only after these workflows have been reviewed.


## Cross-cutting identity and workspace foundation (partial; not the adopted Phase 1 UI milestone)

**Branch:** `feat/hybrid-supervised-multiuser-architecture`

Implemented on this branch:
- Typed contracts for verified external identity claims, users, personal/organisation workspaces, memberships, roles, and permissions.
- Deterministic role-based permission checks for owner, admin, researcher, and viewer.
- SQLite identity/workspace store for local development.
- Idempotent provisioning of a personal workspace for a verified external identity.
- Atomic organisation workspace creation with an initial owner membership.
- Principal loading from persisted memberships for use by a future trusted authentication adapter.
- Unit tests for role permissions, inactive memberships, issuer-scoped external subjects, personal workspace isolation, organisation ownership, and cross-workspace denial.

**Security boundary:** these changes do not implement login, OIDC callback/token validation, session management, invitations, or production authentication. `VerifiedExternalIdentity` must only be constructed after a trusted adapter validates issuer, audience, signature, expiry, and nonce/state. No public API currently exposes identity provisioning.

**Tenant-isolation boundary:** existing evidence, execution, conversation, and artifact stores remain single-user and are not yet workspace-scoped. The application must not be exposed as a multi-user service until those resource families are migrated and tested for cross-workspace denial.

**Validation:** the owner locally reported 72 tests passing after the first RBAC increment. The new identity persistence increment has been added after that run; its tests and Ruff checks still require local execution after pulling the latest branch.

**Next:** run the full test suite and Ruff; then implement a verified authentication adapter and workspace-scoped service/repository access before exposing account or team endpoints.


## Phase 2 — Hybrid model gateway and responsive conversation (in progress)

Implemented on `feat/hybrid-supervised-multiuser-architecture`:
- Provider-neutral `HybridModelGateway` with local/cloud OpenAI-compatible provider routes.
- Task classes for quick chat, structured planning, evidence synthesis, and embeddings; provider task declarations gate route selection.
- `local_only`, `hybrid_approved`, and `cloud_allowed` policy filtering. Hybrid cloud providers require an exact trusted provider allowlist.
- Research cases persist `model_data_policy` and approved cloud-provider IDs. New cases default to `local_only`; the server's environment policy may seed newly created cases. Client payloads cannot set or relax policy.
- The API derives model context from the selected research case for planning and conversation. The policy setter is internal only; no unauthenticated policy-edit route exists.
- Policy is rechecked before every fallback attempt; local failures cannot send prompts to cloud under `local_only`.
- Local providers default to `quick_chat` capability only; wider task support requires explicit configuration and evaluation.
- Provider-attempt audit events record provider, model, task, policy, route reason, outcome, latency, and error type.
- OpenAI-compatible SSE streaming in the provider adapter, FastAPI conversation endpoint, and Streamlit chat; full assistant replies are persisted only after successful completion. The chat UI displays the active case's local/hybrid/cloud policy.
- Mocked tests cover policy routing/fallback, provider capability filtering, audit events, invalid environment combinations, adapter streaming, API streaming/persistence, stream cancellation, and persisted policy validation.

**Remaining Phase 2 work / limitations:**
- No authenticated owner-facing policy-management UI/API yet. Do not expose the application publicly; complete Phase 1 login and workspace-level authorization first.
- Embeddings and provider token-usage/cost accounting are not implemented by the current chat-completions adapter.
- Real local/cloud provider smoke tests and interactive browser testing are still required; automated tests use mocked providers.
- The user-visible Phase 2 exit condition is not met until restricted project context is proven not to egress through any provider/fallback under persisted case policy and stream cancellation is manually verified.

**Next local verification:** pull this branch, run `pytest -q`, then `ruff check src tests && ruff format --check src tests`. Resolve failures before declaring this increment complete.

## Adopted product roadmap — 2026-11-29

**Accepted decisions:** biomedical-first research scope (all diseases and biomedical study types), React + TypeScript + Vite as the primary frontend, hybrid cloud/local model infrastructure. The nine-phase order is recorded in [INTEGRATION_PLAN.md](../INTEGRATION_PLAN.md) and ADR 0005.

**Phase 1 React vertical slice — implementation committed, local validation pending**
- Added `frontend/` with React 19.3, TypeScript and Vite 8.4.
- Added strict frontend contracts and API client for health, research cases, conversations, message history and streamed conversation messages.
- Added same-origin Vite proxy for `/api/*` and `/health`; no permissive FastAPI CORS middleware was introduced.
- Added React workspace with create/select research case, persisted case-linked conversation, streamed assistant response, stop-generation control, local model/data policy status and project context panel.
- Retained Streamlit unchanged as an alternate UI.
- React UI currently covers the first case/chat vertical slice only. Plan/run, literature, evidence, datasets and report workflows still need React parity.
- No frontend package installation, typecheck, production build, or browser smoke test has been performed locally yet. Do not claim the React UI is verified until the owner runs those checks.

**Next owner verification**
1. Pull latest feature branch.
2. Check `node --version` and `npm --version`.
3. Run `cd frontend && npm install && npm run typecheck && npm run build`.
4. Start the existing FastAPI service, then run `cd frontend && npm run dev` and test case creation, case switching, message history, streamed chat, stop-generation, and API/model failure states.
5. Keep Streamlit available until React parity is validated.

**Model-quality guardrail:** the live Qwen3 0.6B smoke test hallucinated the meaning of OSMR; it remains unsuitable for scientific reasoning/paper extraction. Hybrid routing is a target strategy, not proof of adequate cloud model configuration or scientific quality.

