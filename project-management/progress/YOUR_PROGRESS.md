# Scientific Engineering Lead — Progress

**Last updated:** 2026-11-28  
**Status:** First-pass OSMR evidence reconnaissance documented; all source decisions remain pending. The source search is exploratory, not a frozen systematic review. FASTA and omics input validation are separately implemented and passing CI in draft PRs #2 and #4.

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

### OSMR benchmark protocol and source reconnaissance — PR #3
- Independent branch: `feat/osmr-benchmark-protocol`, based on `main`.
- Neutral research question, evidence classes, search/screening requirements, conditional workstream entry gates, deliverables, report requirements, data governance, and prohibited inferences.
- Initial 100-point evaluation rubric with non-compensatory core gates and fatal errors.
- Empty reusable source-manifest template and Draft 2020-12 JSON Schema.
- Added `source_manifest.initial_screening.json` with eight provisional publication/dataset candidates; all remain `pending`.
- Added `source_screening_log.md` with discovery queries, cautious evidence observations, duplicate-cohort caveats, and next verification steps.
- The formal evidence cutoff remains null because the web search so far was reconnaissance, not a preregistered/frozen review.
- Draft PR: https://github.com/Srinath2005-ai/openresearch-ai/pull/3
- CI before the latest source-screening additions: run 28 passed (Ruff lint, Ruff format, 5 tests); CI after additions is pending.

### Omics input validation — PR #4
- Independent branch: `feat/omics-input-validation`, based on `main`.
- Feature-by-sample matrix validation with explicit declared kind: integer counts, nonnegative abundance, or continuous finite values.
- Validates headers, duplicate feature/sample IDs, row widths, numeric cells, missing/non-finite values, value constraints, and numeric-cell cap.
- Sample metadata validator enforces exact sample-ID set alignment and required nonempty design fields.
- GitHub Actions run 34 passed: Ruff lint, Ruff format, 34 pytest tests.
- Draft PR: https://github.com/Srinath2005-ai/openresearch-ai/pull/4
- Limitations: no normalization, imputation, batch correction, differential-expression analysis, or study-design validation; text held in memory.

## Current branch / PR
- Current: `feat/osmr-benchmark-protocol`; PR #3 draft.
- PR #2: FASTA validation; draft, CI run 26 passed.
- PR #4: Omics input validation; draft, CI run 34 passed.
- PR #1: Scientific tool SDK; draft and intentionally parked.
- None of these PRs has been merged.

## OSMR reconnaissance — cautious findings
- Catts et al. (2014) reports OSMR in a selected high-inflammation subgroup (n=8), nominal p=0.0265 among 50 transcripts; it is not among the three transcripts reported to survive Hochberg correction.
- Cai et al. (2022) lists OSMR among ten bulk/imputed cell-type overlap genes. Its cell-level results use CIBERSORTx imputation from normal reference single-cell data; the patient comparison is BrainSeq Phase 2 bulk data (138 cases, 251 controls). It is not an independent replication of BrainSeq.
- BrainSeq Phase 2 offers public processed expression objects for DLPFC and hippocampus, while FASTQ/genotype sources have separate access pathways. It is a candidate reanalysis resource, not independent replication of the 2022 analysis.
- Ruzicka et al. (2024) is a 140-person single-cell multi-cohort study and potential independent cell-resolved validation. OSMR-specific supplement results and data-access requirements are not yet checked.
- GSE307403 is a 63-donor DLPFC Visium spatial dataset (32 schizophrenia, 31 control); raw sequence files have controlled access. The associated 2026 article is a bioRxiv preprint. OSMR feature coverage and metadata remain unverified.
- Yang et al. (2026) is a small early-onset schizophrenia exome/metabolomics study (28 cases, 20 controls) with an exploratory OSMR variant-carrier/metabolite signal; exact variants and table statistics require extraction.

## Files on current branch
- `benchmarks/osmr/benchmark_protocol.json`
- `benchmarks/osmr/evaluation_rubric.json`
- `benchmarks/osmr/source_manifest.template.json`
- `benchmarks/osmr/source_manifest.initial_screening.json`
- `benchmarks/osmr/source_manifest.schema.json`
- `benchmarks/osmr/source_screening_log.md`
- `benchmarks/osmr/README.md`
- `tests/benchmark/test_osmr_benchmark_assets.py`

## Decisions and limitations
- The OSMR protocol is an evaluation specification, not a biological conclusion.
- The initial source screen is provisional and not exhaustive. Every candidate is marked pending.
- Do not set a formal evidence cutoff retroactively; freeze it before the formal benchmark search.
- Do not count multiple analyses of the same BrainSeq cohort as independent replications.
- Imputed cell-type-specific expression is not patient-derived single-cell evidence.
- No source files have been downloaded or checksummed in this reconnaissance step.
- Licensing, data access, sample metadata, OSMR feature coverage, and exact gene-level statistics must be verified before a dataset is approved for analysis.
- Restricted or patient-level data must not be committed.

## Next
1. Run CI on the newly added source manifest, source-screening log, and tests.
2. Retrieve and inspect the underlying supplements/data needed to confirm OSMR-specific gene-level results.
3. Verify BrainSeq and GSE307403 matrix/sample metadata, OSMR feature presence, access terms, and checksums.
4. Review PsychENCODE access and inspect Ruzicka et al. supplementary DEG tables for OSMR.
5. Only after source verification and team approval, freeze the evidence cutoff and launch the formal benchmark reanalysis.
