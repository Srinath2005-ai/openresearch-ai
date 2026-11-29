# Nine-Phase Product Delivery Roadmap

**Status:** Adopted execution baseline v1.0  
**Last updated:** 2026-11-29  
**Plugin architecture:** [PLUGIN_ARCHITECTURE.md](PLUGIN_ARCHITECTURE.md)  
**Parallel workstreams:** [WORKSTREAM_ASSIGNMENTS.md](WORKSTREAM_ASSIGNMENTS.md)  
**Product decisions:** [ADR 0003](decisions/0003-hybrid-supervised-multiuser-architecture.md) and [ADR 0005](decisions/0005-nine-phase-react-biomedical-hybrid-roadmap.md)

## Adopted product decisions

- **Research scope:** biomedical-first. Support diseases, interventions, mechanisms, populations, organisms, and biomedical study designs—not one gene or disease. Expand into other scientific disciplines through independently evaluated domain packs.
- **Frontend:** React + TypeScript as the primary product UI. Keep the existing Streamlit app operational during migration; do not remove it until feature parity and acceptance tests exist.
- **Model strategy:** hybrid. Use capable cloud reasoning when the project data policy explicitly permits it; use local models for offline/private/basic tasks only when they pass task-specific evaluation. The installed Qwen3 0.6B is currently limited to basic connectivity/chat testing and must not be treated as a scientific reasoning model.
- **Architecture:** retain the modular monolith and FastAPI API. Add a provider-neutral frontend API client and versioned contracts. Use the Vite proxy in development rather than broad CORS allowances. Deliver optional research capabilities as built-in plugins under the [plugin architecture contract](PLUGIN_ARCHITECTURE.md); keep identity, project authorization, model/data policy, approvals, orchestration and provenance in the core.
- **Autonomy:** supervised. The orchestrator calls registered tools only; policy checks and human approvals govern consequential actions.

## Delivery principles

1. Preserve and extend the current working FastAPI, evidence ledger, PubMed, GEO, omics, protein/structure, docking, artifact, approval, and Streamlit capabilities.
2. Build end-to-end vertical slices. Do not start parallel subsystems without the contracts and acceptance criteria they need.
3. Security, privacy, provenance, evaluation, and accessibility are cross-cutting requirements from Phase 1 onward; Phase 9 is the production multi-user deployment gate, not the first time security is considered.
4. "All papers" is not a truthful coverage promise. The product must show sources searched, exact queries, screening, retrieval/access states, parse failures, and review boundaries. Never infer that research was not done merely because a paper does not report it.
5. A phase is complete only after its end-to-end acceptance criteria pass. Code existing is not proof of working capability.

## Phase 1 — Professional unified React experience

**Priority:** First  
**Status:** In progress

- Create a React + TypeScript frontend in `frontend/`, using Vite and a typed API client.
- Implement a cohesive research workspace with project selection/creation, responsive layout, backend/model status, persistent case-linked conversations, message history, streamed chat, cancellation, and helpful error states.
- Connect to existing FastAPI case/conversation/health endpoints. Do not duplicate business logic in the browser.
- Keep Streamlit runnable as the legacy UI while React capabilities are added incrementally.
- Establish UI design tokens, reusable components, accessibility, loading/empty/error states, and frontend type/build checks.
- Add feature parity in later vertical slices: plans/runs, literature, evidence, datasets, and artifacts.

**Exit condition:** React can create/select a biomedical research case, reopen its conversation, load persisted history, send a prompt, stream the real backend response, stop generation, and show truthful API/model state. Existing Streamlit workflows continue to run unchanged.

## Phase 2 — Strong hybrid model integration and intelligent routing

**Priority:** Critical  
**Status:** Existing gateway foundation; hardening and capability evaluation required

- Keep every model call behind the provider-neutral Model Gateway.
- Add and benchmark capable cloud reasoning adapters and at least one suitable local model profile. Never infer capability from model size or API compatibility.
- Route by task: quick conversation, query planning, screening assistance, structured extraction, citation verification, evidence synthesis, and classification.
- Enforce `local_only`, `hybrid_approved`, and `cloud_allowed` before context construction/transmission and on every fallback.
- Define data classes and provider allowlists. Keep uploaded/restricted data local unless an authorised owner approves that exact data class and provider.
- Record provider, model, task, route reason, policy decision, latency, retries, token usage and cost when provider telemetry supplies it.
- Add budgets, timeouts, structured-output validation, fallback tests and scientific capability benchmarks.
- The existing Qwen3 0.6B remains a basic chat/connectivity option unless held-out evaluation justifies more tasks.

**Exit condition:** benchmarked routes select a capable eligible model for each task, forbidden data never reaches disallowed providers (including fallback), usage is recorded where available, and model failures are surfaced rather than hidden.

## Phase 3 — Autonomous research orchestrator and tool registry

**Priority:** Critical

- Build one durable research orchestrator, separate from the conversational fast path.
- Add a versioned registry of typed tools with input/output schemas, risk class, permissions, resource profile, and provenance requirements.
- Generate editable plans with objectives, tools, inputs, expected outputs, acceptance criteria, and uncertainties.
- Persist task/step state, checkpoints, events, retry/cancel/pause/resume, and needs-input states.
- Bind approvals to exact tool/version, canonical parameters, input checksums, destination, budget and expiry; revalidate immediately before execution.
- Keep free-form model output out of shell, Python, SQL, and arbitrary filesystem execution.
- Surface real progress events in React; do not invent progress.

**Exit condition:** a read-only multi-step research task can run, pause for an approval-gated action, resume only with a matching approval, recover after backend restart, and create a provenance-complete result.

## Phase 4 — Broad web and biomedical literature discovery

**Priority:** High

- Add provider-neutral connectors for OpenAlex, Crossref, and Europe PMC alongside the current PubMed connector.
- Add a web discovery connector with source-quality and domain policies; distinguish scholarly literature from general web material.
- Build query generation/expansion, controlled vocabulary where supported, filters, pagination, retry/rate-limit handling, and connector failure reporting.
- Normalize metadata and stable IDs (DOI, PMID, PMCID, OpenAlex ID, repository IDs); deduplicate cautiously and preserve preprint/report/study relationships.
- Persist exact query strings, filters, source, retrieval time, result counts, pagination status, duplicates and screening decisions.
- Create a coverage manifest for every search task.

**Exit condition:** one biomedical question can be searched across several connectors with reproducible queries, complete pagination accounting, deduplication, source provenance, and explicit partial/failure states.

## Phase 5 — Full-text paper ingestion, reading and evidence extraction

**Priority:** High

- Resolve legally accessible open full text and user-authorised uploads; never bypass paywalls or access controls.
- Record metadata-only, abstract-only, full-text retrieved, restricted, unavailable, retrieval-failed, and parse-incomplete states distinctly.
- Store immutable originals, hashes, licence/access evidence and retrieval provenance.
- Parse PDF, JATS XML and HTML into sections, paragraphs, tables, figures, captions, references and supplements with stable locators.
- Add a universal study schema plus biomedical profiles: clinical intervention, observational, diagnostic, systematic review/meta-analysis, qualitative, animal/preclinical, in-vitro, omics/bioinformatics, computational/ML, protocol and methods studies.
- Extract aims, design, population/model, sample size, datasets, methods, outcomes, results, exact numerical estimates, limitations, author interpretation, funding/conflicts, and author-stated future work.
- Require source-passage locators for material facts; validate numbers, units, denominators and statistics; flag uncertain/unsupported extraction for review.
- Produce study matrices and support/contradict/uncertain evidence links.

**Exit condition:** a benchmark corpus spanning multiple biomedical study designs is ingested and extracted with measured field accuracy, stable passage citations and truthful access/parse coverage.

## Phase 6 — Long-term research memory and task management

**Priority:** High

- Persist project facts, research decisions, reviewed evidence, hypotheses, exclusions, open questions, tasks, and results as typed records with provenance.
- Separate source facts, human decisions, model-generated suggestions, and unverified assumptions.
- Provide project timeline, task board, research status, reminders/next actions, and resume/recovery.
- Retrieve memory by project and source/evidence links; do not rely on hidden prompt summaries as the system of record.
- Support versioning, correction history, and explicit stale/contradicted knowledge states.

**Exit condition:** a researcher can resume a prior investigation after restart, inspect why a project assertion exists, and distinguish verified records from hypotheses and generated notes.

## Phase 7 — Autonomous data and scientific workflow execution

**Priority:** High

- Preserve and integrate current PubMed, GEO, PyDESeq2, pathway, UniProt/AlphaFold, and optional AutoDock Vina adapters.
- Add biomedical domain workflows for data eligibility, experimental design, transcriptomics, pathway analysis, sequence/structure, and other justified tools.
- Add isolated workers, resource quotas, timeouts, restricted mounts, explicit network policy and versioned environments.
- Require immutable input manifests, parameters, software/model versions, random seeds where relevant, checksums and output manifests.
- Require approval for costly compute, restricted data, external transfers, large downloads and consequential side effects.
- Validate scientific assumptions and data suitability; process exit code alone is not evidence of scientific validity.

**Exit condition:** at least one multi-step biomedical workflow completes through plan → approval → isolated execution → scientific validation → provenance → reproducible report.

## Phase 8 — Independent scientific validation and reproducibility

**Priority:** High  
**Status:** Cross-cutting from Phase 1; formal gate here

- Build manually annotated benchmark sets across diseases, populations, and biomedical study designs.
- Evaluate source coverage, deduplication, full-text parsing, study classification, extraction precision/recall, citation/locator accuracy, numerical fidelity, contradiction detection and scientific calibration.
- Distinguish "reported performed", "explicitly not performed", "failed/negative", "not reported", "not found in reviewed corpus", "inaccessible", "conflicting", "uncertain", and "ongoing".
- Prevent the system from turning silence, failed retrieval or incomplete search into "not done".
- Independently reproduce selected analyses and compare results; test provider outage, malformed output, timeout, partial stream, cancellation, approval mismatch and recovery.
- Track human correction rates, latency, model cost, task success, and policy compliance.

**Exit condition:** independently reviewed benchmarks demonstrate reliable source-grounded conclusions, accurate "done/not-done" semantics, reproducible workflows and tested failure handling within declared limits.

## Phase 9 — Multi-user platform, deployment and security

**Priority:** Later production rollout; security foundations begin in Phase 1

- Complete verified authentication, personal workspaces, organisations, memberships and owner/admin/researcher/viewer roles.
- Enforce workspace/project scope in every service/repository/API/resource and artifact download.
- Migrate hosted deployments to PostgreSQL with migrations; use private object storage, managed secrets and backup/restore.
- Add organisation-level provider/data policies, retention, budgets, quotas and audit access.
- Add monitoring, recovery, incident response, onboarding and controlled releases.
- Run cross-tenant negative tests across cases, conversations, tasks, evidence, approvals and files.
- Keep local single-user, team, and private institutional deployment profiles documented.

**Exit condition:** users from separate organisations cannot access each other's projects, messages, evidence, runs, approvals or artifacts; operational recovery and security review pass.

## Immediate execution order

1. Complete React Phase 1's first vertical slice against existing APIs; keep Streamlit available.
2. Add frontend type/build checks and verify local installation with the user.
3. Harden/evaluate hybrid model routes and capability matrix.
4. Implement orchestrator/tool contracts before broadening autonomous actions.
5. Build discovery and ingestion on those stable workflow/provenance foundations.

## Model training policy

Do not train a foundation model from scratch. Begin with capable hosted/local models, retrieval, structured extraction, evaluation, and routing. Fine-tuning/LoRA is a later controlled experiment only after a measured task-specific failure, reviewed examples, held-out evaluation data, and cost/benefit comparison.

## Release gate

Every feature requires contract compatibility, success/failure tests, privacy policy tests, provenance, reproducible setup, observable errors, and human review before merge/release.