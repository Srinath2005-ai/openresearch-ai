# Project Ownership and Decision Rights

**Status:** Active single-owner model

OpenResearch AI is developed as a single-owner project. The former two-lead allocation is retired. No subsystem is waiting for a separate AI-platform or scientific-engineering lead.

## 1. Human project owner

The repository owner is accountable for:
- product direction, scope, priorities, and release decisions;
- scientific questions, assumptions, benchmark design, and interpretation standards;
- data access, privacy, licensing, and publication/reuse decisions;
- approval of costly, external, destructive, or sensitive operations;
- review and merge of pull requests;
- deployment credentials, infrastructure spending, and production access.

The owner is the final authority for scientific claims and acceptance of research outputs.

## 2. AI engineering assistance

AI coding assistance may:
- inspect the repository and propose architecture;
- implement code, tests, documentation, and workflow adapters;
- review code for correctness, maintainability, and security issues;
- operate connected development tools when explicitly authorized.

AI coding assistance does not:
- independently approve scientific conclusions or costly external actions;
- claim that unexecuted tools or tests have run;
- make scientific, licensing, privacy, or publication decisions on behalf of the owner;
- merge changes or deploy production systems without authorization.

All generated changes remain subject to review and verification.

## 3. Workstream ownership

There is one accountable owner across all workstreams:

| Workstream | Scope |
|---|---|
| Application | Browser UI, FastAPI, projects, uploads, sessions, API contracts |
| AI intelligence | Model adapters, structured planning, orchestration, RAG, evaluation |
| Scientific execution | Tool SDK, allowlist, isolated runners, workflow adapters |
| Scientific methods | Bioinformatics, transcriptomics, protein sequence/structure, docking, MD |
| Reliability | Validation, provenance, artifacts, security, audit, tests, observability |
| Research benchmark | OSMR protocol, source screening, reproducible analyses, reports |
| Operations | Local development, remote compute, deployment, backups, release |

These are code boundaries, not separate teams. The owner may sequence work without cross-team approval.

## 4. Repository workflow

- Keep main stable and use focused feature/fix/documentation branches.
- Use pull requests for meaningful features; do not merge merely because CI passes.
- Every change must include appropriate tests and updated documentation.
- Contract changes must update all affected callers and contract tests in the same change.
- Preserve existing draft PRs until their content is reviewed and either reused, superseded, or closed deliberately.
- Record decisions and known limitations in project-management/decisions/.

## 5. Scientific acceptance

Successful execution is not proof of scientific validity. The owner must be able to inspect the source data, methods, parameters, software versions, output artifacts, validation evidence, and limitations before accepting scientific results.
