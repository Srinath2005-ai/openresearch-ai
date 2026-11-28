# Scientific Engineering Lead — Progress

**Last updated:** 2026-11-28  
**Status:** Omics input validation implemented and passing CI. Three earlier scientific workstreams are available as independent draft PRs.

## Ownership
Scientific tool SDK/registry, bioinformatics and transcriptomics workflows, protein sequence and structure analysis, AlphaFold integration, docking/MD adapters, scientific validation, provenance/reproducibility, OSMR benchmark, and integration oversight.

## Completed workstreams

### Scientific input validation — PR #2
- Independent branch: `feat/scientific-input-validation`, based on `main`.
- Dependency-free FASTA parser for protein, DNA, and RNA.
- Strict alphabet validation, opt-in ambiguous/noncanonical codes, duplicate-ID and length/record limits, error context, normalized sequence SHA-256.
- GitHub Actions run 26 passed: Ruff lint, Ruff format, and 21 pytest tests.
- Draft PR: https://github.com/Srinath2005-ai/openresearch-ai/pull/2
- Limitation: decoded text is held in memory; very large FASTA requires streaming support.

### OSMR benchmark protocol — PR #3
- Independent branch: `feat/osmr-benchmark-protocol`, based on `main`.
- Neutral research question and evidence classes, search/screening requirements, conditional workstream entry gates, deliverables, report requirements, data governance, and prohibited inferences.
- Initial 100-point evaluation rubric with non-compensatory core gates and fatal errors.
- Empty source-manifest template and Draft 2020-12 JSON Schema; no studies or datasets are assumed.
- GitHub Actions run 28 passed: Ruff lint, Ruff format, and 5 benchmark tests.
- Draft PR: https://github.com/Srinath2005-ai/openresearch-ai/pull/3

### Omics input validation — PR #4
- Independent branch: `feat/omics-input-validation`, based on `main`.
- Added feature-by-sample expression-matrix validation with explicit declared value kind: integer counts, nonnegative abundance, or continuous finite values.
- Checks duplicate/empty feature IDs and sample headers, row widths, numeric cells, missing/non-finite values, value constraints, and a numeric-cell cap.
- Added sample metadata validation with exact sample-ID set matching and required nonempty design columns.
- Returns compact summary objects; does not build a dense matrix.
- Added unit tests and docs: `docs/scientific/OMICS_INPUT_VALIDATION.md`.
- GitHub Actions run 33 initially caught formatting only; run 34 passed after formatting correction.
- Run 34: Ruff lint passed, Ruff format passed, and 34 pytest tests passed.
- Draft PR: https://github.com/Srinath2005-ai/openresearch-ai/pull/4

## Current branch / PR
- Current: `feat/omics-input-validation`; PR #4 draft.
- PR #2: FASTA validation; draft, CI passed.
- PR #3: OSMR benchmark protocol; draft, CI passed.
- PR #1: scientific tool SDK; draft and intentionally parked.
- None of these PRs has been merged.

## Current branch files
- `src/openresearch/validation/omics.py`
- `tests/unit/test_omics_validation.py`
- `docs/scientific/OMICS_INPUT_VALIDATION.md`

## Decisions and limitations
- Omics validation does not infer normalization or quantification method from the numerical values.
- It does not assess sample design, covariate adequacy, gene annotation, or biological validity.
- The implementation expects features in rows and samples in columns.
- No transposition, imputation, normalization, batch correction, or differential-expression analysis is performed.
- Input text is held in memory; large matrices need a streaming implementation.
- The OSMR evidence manifest remains empty until sources are actually retrieved and screened.

## Next
1. Complete CI and address any issues.
2. Choose and verify a public OSMR-relevant dataset only after reviewing accession, license, sample metadata, and file provenance.
3. Build a reproducible minimal transcriptomic analysis workflow with prespecified contrasts and covariates.
4. Add structure-file validation after selecting supported input formats and quality requirements.
