# OSMR benchmark

The initial platform benchmark evaluates whether OpenResearch AI can conduct a reproducible, evidence-grounded investigation of OSMR-related biology in schizophrenia research.

It must not assume OSMR is causal, pathogenic, differentially expressed, or therapeutically validated. Expression associations, predicted structures, and docking scores are not sufficient to establish causality or efficacy.

## Protocol assets

- `benchmark_protocol.json` defines the neutral research question, scope, evidence classes, search rules, conditional workstreams, required deliverables, and prohibited inferences.
- `evaluation_rubric.json` defines an initial 100-point scoring rubric, core quality gates, and fatal errors.
- `source_manifest.template.json` is deliberately empty for future formal benchmark runs.
- `source_manifest.initial_screening.json` contains provisional candidates; every source is marked `pending` until exact OSMR results, access terms, and provenance are verified.
- `source_manifest.schema.json` defines the expected metadata for each source record.
- `source_screening_log.md` records the exploratory queries, first-pass evidence observations, and unresolved checks.

## Before a benchmark run

1. Review and approve the protocol and rubric; record their version and Git commit.
2. Set and freeze the evidence cutoff date before searching.
3. Record exact search sources, queries, dates, filters, and screening decisions.
4. Populate the source manifest only with sources that were actually retrieved or inspected. Record stable identifiers, release/version, access terms, retrieval time, and checksums where applicable.
5. Apply entry gates before running transcriptomic, structural, docking, or molecular-dynamics work.
6. Preserve negative findings, contradictions, failed analyses, and skipped work in the report.

The benchmark is a test of platform research quality, not a pre-judged biological hypothesis. A high rubric score does not prove a biological conclusion is true.

## Data restrictions

Do not commit patient-level or restricted human-subject data. Check usage terms before downloading, storing, transforming, or redistributing datasets and derived artifacts. Use stable artifact references and checksums rather than committing large datasets to this repository.
