# Scientific Engineering Lead — Progress

**Last updated:** 2026-11-28  
**Status:** OSMR benchmark protocol drafted and passing CI. FASTA validation is separately implemented and passing CI in draft PR #2. PR #1 remains parked.

## Ownership
Scientific tool SDK/registry, bioinformatics and transcriptomics workflows, protein sequence and structure analysis, AlphaFold integration, docking/MD adapters, scientific validation, provenance/reproducibility, OSMR benchmark, and integration oversight.

## Completed workstreams

### Scientific input validation — PR #2
- Independent branch: `feat/scientific-input-validation`, based on `main`.
- Added dependency-free FASTA parsing for protein, DNA, and RNA.
- Added strict alphabet validation, opt-in ambiguous/noncanonical codes, duplicate-ID and length/record limits, clear error context, and normalized sequence SHA-256.
- GitHub Actions run 26 passed: Ruff lint, Ruff format, and 21 pytest tests.
- Draft PR: https://github.com/Srinath2005-ai/openresearch-ai/pull/2
- Limitation: parser reads decoded text into memory; large genome-scale FASTA requires streaming support.

### OSMR benchmark protocol — PR #3
- Independent branch: `feat/osmr-benchmark-protocol`, based on `main`.
- Drafted a neutral research question and evidence classes.
- Defined inclusion/exclusion rules, reproducible search requirements, conditional workstream entry gates, required deliverables, report requirements, prohibited inferences, and data-governance constraints.
- Added a 100-point evaluation rubric with non-compensatory core quality gates and fatal errors.
- Added an empty source-manifest template and JSON Schema; no studies or datasets have been populated or assumed.
- GitHub Actions run 28 passed: Ruff lint, Ruff format, and 5 benchmark tests.
- Draft PR: https://github.com/Srinath2005-ai/openresearch-ai/pull/3

## Current branch / PR
- Branch: `feat/osmr-benchmark-protocol`
- PR #3: draft; CI run 28 succeeded.
- Separate draft PR #2: FASTA validation; CI run 26 succeeded.
- Separate parked draft PR #1: scientific tool SDK; not merged.

## Files on current branch
- `benchmarks/osmr/benchmark_protocol.json`
- `benchmarks/osmr/evaluation_rubric.json`
- `benchmarks/osmr/source_manifest.template.json`
- `benchmarks/osmr/source_manifest.schema.json`
- `benchmarks/osmr/README.md`
- `tests/benchmark/test_osmr_benchmark_assets.py`

## Decisions and limitations
- The OSMR protocol is an evaluation specification, not a literature review or biological conclusion.
- The source manifest is intentionally empty until sources are actually retrieved and screened.
- The benchmark evidence cutoff must be frozen before searching.
- Transcriptomics, structures, docking, and MD are conditional on data quality, provenance, scientific justification, and required approvals.
- Restricted or patient-level data must not be committed.
- The rubric is a draft and requires calibration on pilot benchmark runs.

## Next
1. Build reusable omics input validation for expression matrices and sample metadata.
2. Identify eligible public transcriptomic datasets only after checking accession, license, sample metadata, and file provenance.
3. Implement one minimal, reproducible transcriptomic reanalysis workflow.
4. Return to the SDK when its review and integration are ready.
