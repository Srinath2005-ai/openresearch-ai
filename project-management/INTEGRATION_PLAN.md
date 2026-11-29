# Delivery Roadmap

**Status:** Active roadmap v0.3  
**Last updated:** 2026-11-29  
**Product decisions:** [ADR 0003](decisions/0003-hybrid-supervised-multiuser-architecture.md)

The project is delivered as end-to-end vertical slices. Retain and harden the existing FastAPI/Streamlit scientific workflow prototype; do not restart from an empty scaffold or rebuild the UI before the backend architecture is ready.

## Phase 0 — Repository and prototype baseline

- Keep `main` stable and work on focused feature branches.
- Review the existing application branch and draft PR #6; preserve it until its work is deliberately adopted or superseded.
- Record product choices: hybrid model inference, supervised autonomy, individuals and teams.
- Establish an explicit gap list between the current single-user prototype and the target product.
- Capture the existing test/CI baseline; do not claim tests passed without running them.

**Exit condition:** the product architecture, current capability boundaries, and implementation branch are documented.  
**Status:** architecture decision and target docs are being established on `feat/hybrid-supervised-multiuser-architecture`.

## Phase 1 — Identity, tenancy, and persistence foundation

- Define users, personal workspaces, organisations, memberships, roles, and project ownership.
- Introduce a verified authenticated-principal dependency; local development identity must be disabled outside development/test.
- Enforce project/workspace scope in services and repositories for conversations, research runs, evidence, approvals, and artifacts.
- Add owner/admin/researcher/viewer permissions and audit events.
- Add schema migrations and a persistence abstraction. Keep SQLite for local single-user development; add PostgreSQL for multi-user integration and hosted use.
- Scope artifact identifiers and downloads to an authorised project; prevent path-based access.
- Add cross-user and cross-organisation negative tests for every resource family.

**Exit condition:** two users in separate organisations cannot access each other's projects, messages, evidence, approvals, runs, or files; role tests prove allowed and denied operations.

## Phase 2 — Hybrid Model Gateway and responsive conversation

- Put all current model calls behind a provider-neutral Model Gateway.
- Support configured cloud and local provider adapters without hard-coded provider logic in services.
- Add task classes for quick chat, structured planning, evidence synthesis, and (later) embeddings.
- Implement project data policies: local-only, hybrid-approved, and cloud-allowed.
- Enforce policy before prompt/context transmission and again on provider fallback.
- Record provider, model, routing reason, policy result, latency, and available usage/cost metadata.
- Add streaming conversation responses, cancellation, timeouts, and bounded context selection.
- Evaluate local-model capability by task; do not use a weak local model for complex scientific reasoning merely because it is available.

**Exit condition:** chat streams a useful response quickly and policy tests prove forbidden project content cannot reach remote providers, including through fallback.

## Phase 3 — Universal research discovery, full-text ingestion, and evidence mapping

**Detailed target:** [Universal Research Engine specification](UNIVERSAL_RESEARCH_ENGINE.md)

- Make the research workflow disease-agnostic and study-design-aware. The first complete domain pack is biomedical; other disciplines require their own profiles and evaluation sets.
- Add provider-neutral scholarly connectors for OpenAlex and Crossref alongside PubMed; add Europe PMC for biomedical full-text-aware discovery and retrieval. Preserve connector-specific limits and failures.
- Generate explicit search strategies from the research question, execute and paginate every declared source, deduplicate records, and persist exact queries, timestamps, result counts, screening decisions, and exclusions.
- Add a coverage manifest. Never claim "all papers" or global novelty; state exactly which sources and records were searched, screened, retrieved, inaccessible, or excluded.
- Add rights/access-aware full-text resolution. Retrieve only legally accessible or user-authorized content; never bypass paywalls or redistribute restricted documents.
- Store immutable originals and checksums; parse PDF, XML, and HTML into sections, paragraphs, tables, figures, references, and supplements with stable source locators and parse-completeness warnings.
- Add a universal study core schema plus study-design profiles. Extract research aims, designs, population/model, sample sizes, data, methods, outcomes, results, numerical estimates, limitations, author-stated future work, funding/conflicts, and data/code availability.
- Link every material extracted fact to an exact passage and document locator. Validate numbers, units, identifiers, and statistics; flag unsupported or uncertain claims rather than synthesizing them as facts.
- Represent research activity statuses distinctly: performed, explicitly not performed, failed/negative, not reported, not found in the reviewed corpus, inaccessible, conflicting, uncertain, and ongoing.
- Produce a study map, evidence matrix, findings/contradictions, coverage report, and source-linked gap analysis. Add PRISMA-compatible reporting when the task is conducted as a systematic review.
- Retain the existing manual evidence ledger as a human review and correction layer; do not silently promote AI extraction to accepted evidence.

**Exit condition:** a bounded multi-source review can discover, deduplicate, retrieve permitted full text, parse and extract a benchmark set spanning multiple biomedical study designs, and produce a coverage-audited research landscape where every material claim has a source locator and "not done" is never inferred from silence.

## Phase 4 — Supervised research-agent runtime

- Separate the chat fast path from durable research tasks.
- Implement a single orchestrator that creates typed plans and calls only registered tools.
- Persist task/step state, checkpoints, events, expected outputs, and acceptance criteria.
- Add a policy engine and human approval queue.
- Bind approvals to exact tool version, parameters, input checksums, destination, resource estimate, approver, and expiry.
- Add pause, resume, cancel, retry, and needs-input states.
- Stream real progress events to the UI; never fabricate progress or results.
- Evaluate a durable workflow engine only when recovery requirements demand it.

**Exit condition:** an agent completes a multi-step read-only literature task, pauses for a consequential action, resumes only after matching approval, survives restart, and produces a traceable report.

## Phase 5 — Scientific execution hardening

- Preserve current PubMed, GEO, PyDESeq2, pathway, UniProt/AlphaFold, and optional Vina adapters.
- Convert tools to versioned contracts with risk, permission, resource, input, and output definitions.
- Isolate execution and add quotas, timeouts, logs, restricted mounts, and explicit network policy.
- Bind every execution to immutable input references and canonical parameter manifests.
- Add domain validation beyond process exit codes.
- Require evidence that GEO expression values are defensible raw counts before DESeq2; do not infer raw-count status from integer-like values.
- Keep external gene-list transfers separately approved.
- Add scientific controls and validation datasets where the workflow requires them.

**Exit condition:** at least one scientific workflow has a complete approval → isolated execution → validation → provenance → reproducible report path.

## Phase 6 — Team collaboration and deployment pilot

- Add shared project membership, comments/decisions, assignment, and activity history after tenancy is reliable.
- Add authenticated deployment, PostgreSQL, private object storage, secret management, and backup/restore.
- Support a private worker and local model runtime for restricted institutional data.
- Configure per-organisation approved cloud providers, data retention, model budgets, and quotas.
- Add monitoring, incident logging, service recovery, and controlled onboarding.
- Keep local, hosted, and hybrid institutional deployment profiles documented.

**Exit condition:** an individual and a laboratory team can safely complete a research workflow in separate workspaces under the correct data/model policies.

## Phase 7 — Evaluation and release readiness

- Create benchmark sets across multiple diseases and study designs for literature coverage, full-text parsing, study classification, extraction, citation verification, contradiction handling, gap-status accuracy, tool selection, planning, scientific validation, and cross-tenant security.
- Maintain manually annotated gold sets with independent reviewers; measure extraction accuracy and citation support by study profile.
- Independently review scientific conclusions and analysis inputs.
- Measure task completion, citation support, recovery, privacy enforcement, latency, and cost.
- Test provider outages, malformed model outputs, timeouts, worker failures, approval expiry, and partial completion.
- Publish reproducible installation/deployment guides and explicit capability limitations.
- Release only after security, scientific, and operational gates pass.

**Exit condition:** repeatable evaluation demonstrates safe, traceable operation within the product's declared capability boundaries.

## Model training policy

Do not train a foundation model from scratch. Begin with existing hosted and local models plus retrieval. Fine-tuning/LoRA is a later experiment and requires a measured task-specific weakness, reviewed examples, held-out evaluation data, and a cost/benefit comparison against prompt, routing, and retrieval improvements.

## Integration/release gate

A feature is not ready because it works once on a laptop. Require:
1. contract and API compatibility;
2. success and failure tests;
3. tenant authorization and approval checks where applicable;
4. model data-policy checks and no forbidden egress;
5. provenance and artifact integrity;
6. reproducible setup and documentation;
7. human review before merge/release.
