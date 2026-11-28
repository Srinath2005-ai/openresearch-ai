# Scientific Engineering Lead — Progress

**Last updated:** 2026-11-28  
**Status:** Sequence and omics input validators implemented in separate draft PRs. OSMR source reconnaissance is documented but not a frozen review. PR #1 remains parked.

## Ownership
Scientific tool SDK/registry, bioinformatics and transcriptomics workflows, protein sequence and structure analysis, AlphaFold integration, docking/MD adapters, scientific validation, provenance/reproducibility, OSMR benchmark, and integration oversight.

## Completed workstreams

### FASTA input validation — PR #2
- Branch: `feat/scientific-input-validation`, based on `main`.
- Dependency-free FASTA parser for protein, DNA, and RNA; strict alphabets, opt-in ambiguity and U/O residues, duplicate-ID/length checks, contextual errors, and normalized sequence SHA-256.
- CI run 26 passed: Ruff lint, Ruff format, 21 tests.
- Draft PR: https://github.com/Srinath2005-ai/openresearch-ai/pull/2
- Limitation: text API holds whole input in memory; large FASTA requires streaming support.

### OSMR benchmark and source reconnaissance — PR #3
- Branch: `feat/osmr-benchmark-protocol`, based on `main`.
- Neutral research question, evidence classes, source rules, conditional workstream gates, report requirements, and prohibited inferences.
- 100-point rubric with core gates and fatal errors; empty source template and schema.
- Added eight provisional candidate publication/dataset records, all marked pending, and an exploratory source-screening log. Formal evidence cutoff remains unset.
- CI run 38 passed: Ruff lint, Ruff format, 7 tests.
- Draft PR: https://github.com/Srinath2005-ai/openresearch-ai/pull/3

### Omics table validation — PR #4
- Branch: `feat/omics-input-validation`, based on `main`.
- Validates feature-by-sample tables with explicitly declared integer-count, nonnegative-abundance, or continuous value kind.
- Validates sample metadata with exact sample-ID matching and required nonempty columns.
- Adds streaming APIs for text-line iterables; no dense matrix is materialized. Retains IDs to detect duplicates and align metadata.
- Latest CI run 43 passed: Ruff lint, Ruff format, 38 tests.
- Draft PR: https://github.com/Srinath2005-ai/openresearch-ai/pull/4

### 10x MEX validation — current PR #5
- Branch: `feat/10x-mex-validation`, based on `main`.
- Adds standard-library streaming validation for Matrix Market integer coordinate files plus features/barcodes TSV streams.
- Checks matrix header, dimensions, declared/observed nonzero count, positive integer values, one-based coordinate bounds, unique IDs/barcodes, and exact row/dimension alignment.
- Accepts gzip-decoded streams without loading the sparse matrix into memory.
- Tests/docs added; CI pending.
- Draft PR: https://github.com/Srinath2005-ai/openresearch-ai/pull/5

## Current branch / PR state
- Current: `feat/10x-mex-validation`; PR #5 draft.
- PR #2: FASTA input validation; draft.
- PR #3: OSMR benchmark and source reconnaissance; draft.
- PR #4: dense/streaming expression and metadata validation; draft.
- PR #1: scientific Tool SDK; intentionally parked as draft.
- No PRs have been merged.

## OSMR reconnaissance caveats
- Catts et al. (2014): OSMR appears in a small high-inflammation subgroup, nominal p=0.0265, n=8; not among the three reported to survive Hochberg correction.
- Cai et al. (2022): OSMR is among ten bulk/imputed cell-type overlap genes. Cell-type values are CIBERSORTx-inferred, not patient single-cell measurements; the paper uses BrainSeq Phase 2.
- BrainSeq Phase 2 is a candidate for bulk reanalysis; Cai et al. is not an independent replication of it.
- Ruzicka et al. (2024): 140-person multi-cohort single-nucleus resource; OSMR supplement result and access terms remain unverified.
- GSE307403: candidate 63-donor DLPFC Visium dataset; raw files controlled access, processed files publicly listed; OSMR feature coverage still unverified; associated publication is a preprint.
- Yang et al. (2026): exploratory OSMR variant-carrier/metabolite observation in a small early-onset cohort; exact variants and statistics require extraction.
- Source screen is not exhaustive or preregistered. The formal evidence cutoff remains null until frozen before the actual benchmark run.

## Engineering limitations
- FASTA and dense table convenience APIs accept full text; streaming omics APIs reduce matrix memory requirements.
- The 10x MEX validator retains feature ID and barcode sets, so label memory scales with the number of features/barcodes, but streams matrix coordinate values.
- MEX validation does not detect duplicate coordinate pairs and does not confirm OSMR feature presence or biological relevance.
- No data files were downloaded or checksummed in the reconnaissance step.
- Licensing, accession, exact matrix/metadata provenance, and OSMR coverage must be verified before analysis.
- No normalization, imputation, batch correction, differential-expression analysis, or external scientific binary execution is implemented by these validators.

## Next
1. Complete CI and fix any 10x MEX issues.
2. Verify OSMR feature coverage and sample metadata in one approved public dataset.
3. Add reproducible source checksums and an analysis-ready dataset manifest.
4. Implement a prespecified statistical reanalysis only after the dataset, contrasts, covariates, licensing, and provenance pass review.
