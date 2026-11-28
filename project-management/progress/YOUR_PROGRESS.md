# Project Owner — Development Progress

**Last updated:** 2026-11-28  
**Operating model:** Single owner; all workstreams are managed in one repository and sequenced through focused branches.

## Current baseline

- Repository and CI bootstrap are present on main.
- Existing work in draft PRs #1–#5 includes a first-generation scientific tool SDK, protein composition, FASTA validation, an exploratory OSMR benchmark protocol/source screen, omics validation, and 10x MEX validation.
- Those PRs remain unmerged and require deliberate review before adoption.
- The application work is being built on PR #6, which remains draft and unmerged.

## Completed on feat/single-owner-app-foundation

- Replaced the former two-lead model with a single-owner decision process, roadmap, and archived previous second-lead progress log.
- Added FastAPI health and structured research-plan endpoints.
- Added a Streamlit browser workspace for research question intake and plan display.
- Added an OpenAI-compatible chat adapter configured through environment variables.
- Added strict Pydantic research request, plan, and step schemas.
- Added persistent research cases in SQLite.
- Added source registration with DOI, PMID, or URL identifiers, access level, and license/terms notes.
- Added research-scoped claim-level evidence records tied to both a source and a research case.
- Captured claim type, relation to the research question, study design, population/model, limitations, source locator, and provisional assessment rationale.
- New evidence starts unreviewed; review state changes are retained in append-only history.
- Added API and Streamlit flows for case creation, source registration, evidence curation, and review.
- Added unit and API integration tests and updated local development documentation.

## Validation

- GitHub Actions CI run #73 passed on head `e16069295122d2d45c0f29130a3c97d3f583fd94`.
- Ruff lint passed.
- Ruff format check passed.
- pytest: 17 passed.
- Tests use temporary SQLite databases and deterministic test fixtures; they do not access PubMed, Crossref, a live model endpoint, or scientific binaries.

## Current limitations

- Source metadata is entered manually. PubMed/Crossref retrieval, source metadata verification, full-text ingestion, and automated claim extraction are not implemented.
- AI-assisted extraction can be labelled but is not generated or independently verified.
- Assessment levels are provisional curator judgments, not calibrated evidence grades.
- Review history is append-only, but reviewer identity is not authenticated.
- SQLite is a single-user local store; there is no multi-user tenancy, production authentication, remote database, or backup workflow.
- Generated plans are not yet persisted as a run record.
- No scientific tool execution, isolated workers, docking, molecular dynamics, or production deployment is included.
- Streamlit has passed static linting but has not yet been manually smoke-tested in a browser. Live model inference has not been tested in this environment.

## Next milestones

1. Add literature search/metadata retrieval through a documented public scholarly API, beginning with PubMed; keep source saving an explicit user action.
2. Add evidence-quality appraisal templates and benchmark-specific search logs for the OSMR case.
3. Persist plan/run state and bind approved plans to research cases.
4. Review and deliberately adopt reusable validated code from PRs #1–#5.
5. Harden the tool SDK with persistent approvals, isolated execution, quotas, and artifact provenance.
6. Implement one reproducible scientific workflow before adding heavier compute engines.
