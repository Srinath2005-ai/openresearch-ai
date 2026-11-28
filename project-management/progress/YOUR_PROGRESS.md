# Project Owner — Development Progress

**Last updated:** 2026-11-28  
**Operating model:** Single owner; all workstreams are managed in one repository and sequenced through focused branches.

## Current baseline

- Repository and CI bootstrap are present on main.
- Existing work in draft PRs #1–#5 includes a first-generation scientific tool SDK, protein composition, FASTA validation, an exploratory OSMR benchmark protocol/source screen, omics validation, and 10x MEX validation.
- PR #5 CI is green on its latest verified head. The other PRs remain unmerged and require their own review before adoption.
- The repository does not yet have persistent project state, literature RAG, isolated scientific workers, or an integrated docking workflow.

## Completed on feat/single-owner-app-foundation

- Replaced the former two-lead model with a single-owner decision process, roadmap, and archived previous second-lead progress log.
- Added FastAPI health and structured research-plan endpoints.
- Added a Streamlit browser workspace for question intake and plan display.
- Added an OpenAI-compatible chat adapter configured through environment variables.
- Added strict Pydantic research request, plan, and step schemas.
- Added model-adapter, planner, and API integration tests.
- Added local setup and runtime-boundary documentation.
- GitHub Actions CI run #59 passed: Ruff lint, Ruff format, and 9 tests.

## Current limitations

- Live inference against a configured external/local model endpoint has not been smoke-tested because no model endpoint credentials or local runtime are available in this repository session.
- The UI is a local prototype; authentication, persistent projects, file uploads, and multi-user tenancy are not implemented.
- No model training, RAG, docking, molecular dynamics, isolated scientific workers, or production deployment is included in this slice.

## Next milestones

1. Review and deliberately adopt reusable code from PRs #1–#5 into the single development path.
2. Add persistent project/run state and literature retrieval with source-level citations.
3. Harden the tool SDK with persistent approvals, isolated execution, quotas, and provenance.
4. Implement a reproducible AutoDock Vina workflow before adding more expensive scientific engines.
