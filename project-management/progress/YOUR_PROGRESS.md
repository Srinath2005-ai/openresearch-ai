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
- Added PubMed metadata search using NCBI E-utilities ESearch and ESummary.
- PubMed results are metadata-only candidates; the researcher explicitly saves individual records into the evidence ledger.
- Added optional NCBI email/API-key environment configuration and an in-process request throttle for the single-worker prototype.
- Added API and Streamlit flows for case creation, PubMed search, source registration, evidence curation, and review.
- Added unit and API integration tests and updated local development documentation.

## Validation

- GitHub Actions CI run #86 passed on head `416f0fdc92b4b95ddaac0a3a633ddbab87579719`.
- Ruff lint passed.
- Ruff format check passed.
- pytest: 26 passed.
- PubMed tests use mocked NCBI HTTP responses. No live PubMed query was executed by the test suite.
- Tests do not call a live model endpoint or scientific binaries.

## Current limitations

- PubMed search is a bounded bibliographic metadata search, not a comprehensive/systematic literature review and not a search across all scholarly databases.
- Search results are not automatically saved. Full text and abstracts are not downloaded or indexed.
- Source metadata returned by PubMed is not independently verified against publisher records; full-text availability and reuse rights are not inferred.
- Claims are manually curated. The platform does not yet extract claims automatically or verify that a paraphrase accurately represents the source.
- Assessment levels are provisional curator judgments, not calibrated evidence grades.
- Review history is append-only, but reviewer identity is not authenticated.
- SQLite is a single-user local store; there is no multi-user tenancy, production authentication, remote database, or backup workflow.
- Generated plans are not yet persisted as a complete run record.
- No scientific tool execution, isolated workers, docking, molecular dynamics, or production deployment is included.
- Streamlit has passed static linting but has not yet been manually smoke-tested in a browser. Live model inference has not been tested in this environment.

## Next milestones

1. Add a reproducible OSMR search protocol with a frozen evidence cutoff, documented search strings, search date, and source screening decisions.
2. Add evidence appraisal templates that separate study design, risk of bias, directness, consistency, and limitations; do not present the provisional labels as calibrated certainty.
3. Persist research plans and their revisions as run records linked to research cases.
4. Review and deliberately adopt reusable validated code from PRs #1–#5.
5. Harden the tool SDK with persistent approvals, isolated execution, quotas, and artifact provenance.
6. Implement one reproducible scientific workflow before adding heavier compute engines.
