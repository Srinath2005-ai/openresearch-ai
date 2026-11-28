# Delivery Roadmap

**Status:** Active single-owner roadmap v0.2

The objective is to build a real browser-based research application, then connect it to reproducible scientific workflows. Work is sequenced as vertical slices; do not build disconnected subsystems without an end-to-end demonstration.

## Phase 0 — Consolidate the repository

- Retire the former two-lead ownership model.
- Review draft PRs #1–#5 and decide which components are reusable.
- Keep unreviewed branches intact; do not merge them automatically.
- Establish the single-owner decision process, development guide, and roadmap.
- Keep CI green and main stable.

**Exit condition:** project docs match the single-owner model and the retained code has a documented adoption plan.

## Phase 1 — Runnable application foundation

- FastAPI application with health and versioned research-plan endpoints.
- Streamlit browser workspace for research request intake and plan display.
- Provider-neutral OpenAI-compatible chat adapter with environment-based configuration.
- Strict Pydantic request/plan schemas and deterministic error handling.
- Tests for API behaviour and structured plan validation.

**Exit condition:** a user can open the UI, submit a question, have a configured model return a validated structured plan, and inspect the plan. No scientific execution is implied at this stage.

## Phase 2 — Research knowledge and project state

- Project/run identifiers and persistent storage.
- Document ingestion and literature metadata.
- Retrieval with source-level citations and evidence records.
- Checkpointed research workflow with recoverable state.
- Evaluation of citation support, coverage, contradiction handling, and uncertainty.

**Exit condition:** a research plan can be supported by retrieved, traceable evidence.

## Phase 3 — Secure scientific execution

- Adopt and harden the scientific tool SDK.
- Implement persistent approval state and execution records.
- Add isolated worker execution with allowlists, timeouts, quotas, restricted mounts, and logs.
- Validate input/output artifacts and preserve checksums/provenance.
- Start with lightweight deterministic tools before external binaries.

**Exit condition:** one real registered tool can run through approval, isolation, validation, and provenance capture.

## Phase 4 — First molecular docking workflow

- Receptor and ligand input validation.
- Documented receptor/ligand preparation and binding-site provenance.
- AutoDock Vina adapter and isolated execution environment.
- Pose and interaction analysis, controls, and report generation.
- Optional GNINA rescoring only after the Vina workflow is reproducible.
- Validate on known test systems; never interpret scores as proof of binding or efficacy.

**Exit condition:** the application can execute an approved docking workflow and show reproducible inputs, parameters, results, and limitations.

## Phase 5 — OSMR benchmark and broader scientific workflows

- Freeze benchmark question, inclusion criteria, source manifest, and evaluation rubric.
- Literature/evidence synthesis with claim-level citations.
- Reproducible transcriptomic analysis where access and provenance permit.
- Protein sequence/structure analysis and confidence assessment.
- Docking only if a specific ligand, receptor state, and binding site are scientifically justified.
- Build at least one additional non-OSMR benchmark.

**Exit condition:** benchmark runs are reproducible and can be scored against predeclared criteria.

## Phase 6 — Deployment and scale

- Deploy the browser UI and API with authentication and secrets management.
- Add remote CPU/GPU workers and object storage where required.
- Add observability, backups, quotas, and recovery tests.
- Evaluate cost, latency, and reliability before adding distributed services.

**Exit condition:** a controlled, documented deployment can serve a real research workflow.

## Model training policy

Do not train a foundation model from scratch. Begin with an existing model and retrieval. Fine-tuning/LoRA is a later experiment, not a prerequisite. It requires a measured task-specific weakness, reviewed examples, held-out evaluation data, and a cost/benefit comparison against prompt and retrieval improvements.

## Integration/release gate

A feature is not ready because it works once on a laptop. Require:
1. contract and API compatibility;
2. success and failure tests;
3. safe execution and permission checks where tools run;
4. provenance and artifact integrity;
5. documentation and reproducible setup;
6. human review before merge/release.
