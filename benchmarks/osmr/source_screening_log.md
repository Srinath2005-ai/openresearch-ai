# OSMR benchmark — initial source reconnaissance

**Protocol:** `osmr-schizophrenia-evidence-assessment`, draft v0.1.0  
**Reconnaissance date:** 2026-11-28  
**Status:** Provisional screening only; not a frozen systematic review or benchmark run.

## Important protocol boundary

This search began as source reconnaissance while building the benchmark protocol. The formal evidence cutoff is intentionally still `null`. It must be set and frozen by the research team before a formal benchmark search begins. This log does not retroactively claim that today's reconnaissance was a preregistered or exhaustive search.

All records in `source_manifest.initial_screening.json` are marked `pending`. None is approved as final benchmark evidence. No data files have been downloaded, no source checksums have been calculated, and licensing/access conditions have not all been verified.

## Queries used for initial discovery

Search engine: general web search. Queries were run on 2026-11-28.

- `OSMR schizophrenia Catts 2014 astrocyte markers high inflammation p 0.0265 Hochberg 50 transcripts`
- `Cai 2022 OSMR BrainSeq Phase 2 CIBERSORTx schizophrenia cell types 138 251`
- `GSE307403 GEO 63 donors schizophrenia DLPFC Visium 2026 processed matrices license`
- `Ruzicka 2024 Science single-cell multi-cohort schizophrenia transcriptome 140 donors OSMR supplementary data syn25922167`
- `OSMR early-onset schizophrenia exome sequencing metabolite profiling 2026 PMID 42620925`
- `BrainSeq Phase 2 DLPFC RNA sequencing processed RangedSummarizedExperiment public license data access hg38 GENCODE v25`
- Targeted follow-up: `"OSMR" "An Integrative Analysis of Identified Schizophrenia-Associated Brain Cell Types and Gene Expression Changes"`
- Targeted follow-up: `"OSMR" "Single-cell multi-cohort dissection of the schizophrenia transcriptome"`
- Targeted follow-up: `"OSMR" "lysoPC 20:2" "belnnin A"`

Sources consulted included PubMed, the SAGE article page, the open-access IJMS/PMC article, NCBI GEO/BioProject, the BrainSeq Phase 2 portal, Nature Communications, and the PsychENCODE/PubMed record for the Science paper.

## Preliminary evidence observations

### 1. Catts et al. (2014) — direct but weak subgroup signal

The paper reports a high-inflammation schizophrenia subgroup in which 12 of 50 queried astrocyte-associated transcripts were nominally elevated. OSMR appears in the table with `p = 0.0265` (reported `t(7.144) = 2.321`). Only FBLN5, STEAP4, and SERPINA3 are reported to survive Hochberg correction. The RNA-seq screen used a subset of 20 schizophrenia cases and 20 controls, while the specific high-inflammation subgroup was `n = 8`.

**Interpretation:** a direct, hypothesis-generating OSMR expression observation in a small, selected subgroup. It is not a robust cohort-wide result, does not survive the reported multiple-testing correction, and does not establish causality.

### 2. Cai et al. (2022) — OSMR in a reanalysis, not independent replication

The article names OSMR among ten genes overlapping bulk RNA-seq DEGs and cell-type-specific DEG results. The bulk DLPFC expression analysis used BrainSeq Phase 2 data from 138 schizophrenia cases and 251 controls older than 18. The authors state that no human schizophrenia patient single-cell RNA-seq data were available; they used CIBERSORTx to infer cell proportions and cell-type-specific expression using reference single-cell data from normal adult MTG and ACC.

**Interpretation:** the cell-type-specific component is computational deconvolution/imputation, not direct patient single-cell evidence. This paper reuses BrainSeq Phase 2 and must not be counted as an independent replication of a BrainSeq reanalysis. OSMR's precise direction, gene-level statistics, and specific cell-type pattern still require extraction from Figure 5 and its underlying data.

### 3. BrainSeq Phase 2 — useful candidate for reproducible reanalysis

The project portal lists processed RangedSummarizedExperiment objects aligned to hg38/GENCODE v25 for DLPFC and hippocampus, plus linked phenotype information and processed result objects. Raw FASTQ is distributed through Globus and genotype data require dbGaP access. The portal summary describes 551 individuals across regions; the Cai article used an adult DLPFC subset of 138 cases and 251 controls.

**Interpretation:** likely the most practical first reanalysis candidate because processed data are listed publicly. It is the same underlying cohort used by Cai et al.; it cannot independently validate that paper. Before use, verify object versions, exact sample and diagnosis mapping, available covariates, license/usage terms, OSMR gene-row mapping, and checksums.

### 4. Ruzicka et al. (2024) — independent cell-resolved candidate

The Science paper reports single-cell analysis of postmortem prefrontal cortex from 140 individuals across two independent cohorts. It lists supplementary merged differential-expression tables and reproducible-gene tables. The source data are linked through PsychENCODE/Synapse resource `syn25922167`.

**Interpretation:** high-value candidate for independent cell-resolved validation. OSMR-specific detection and differential-expression results have not yet been extracted from the supplementary data. Portal access, permitted reuse, and attribution requirements must be checked.

### 5. GSE307403 / Kwon et al. (2026) — spatial candidate; preprint status

GEO lists 63 postmortem DLPFC Visium samples: 32 schizophrenia donors and 31 neurotypical controls. It lists processed per-sample matrix/features/barcodes and spatial-image files. Raw human sequence data are routed to dbGaP controlled access. The associated article is listed as a bioRxiv preprint dated 2026-02-16; GEO was last updated 2026-06-25.

**Interpretation:** potentially valuable spatial validation, but not yet OSMR evidence. Confirm OSMR is present in the feature matrices, inspect sample metadata and covariates, determine which processed artefacts are analysis-ready, and verify reuse terms. Do not describe the preprint as peer-reviewed. The dataset and its associated preprint are one research resource, not independent replications. The listed supplementary volume is large enough that full local processing is not appropriate for the project's 8 GB development laptop without a reduced or remote workflow.

### 6. Yang et al. (2026) — exploratory early-onset genetics/metabolomics lead

The article abstract reports whole-exome sequencing and serum metabolomics in 28 early-onset schizophrenia patients and 20 healthy controls. Targeted full-text search identifies OSMR variant carriers in an analysis of two metabolite changes, but the accessible text has inconsistent spelling for one metabolite name and does not, by itself, establish an OSMR schizophrenia-risk association.

**Interpretation:** potentially direct genotype-to-metabolite evidence within a very small case cohort. Exact OSMR variant IDs, carrier counts, statistical testing, multiple-testing correction, and table consistency must be extracted before it is graded. It must not be conflated with evidence that OSMR variants cause schizophrenia.

## Current source disposition

| Source | Evidence role | Initial status | Main reason |
|---|---|---|---|
| Catts 2014 | Direct OSMR expression, selected subgroup | Pending | Nominal p-value; n=8 subgroup; does not survive reported correction |
| Cai 2022 | OSMR in bulk/imputed cell-type DEG overlap | Pending | Same BrainSeq cohort; CIBERSORTx is imputation, not patient single-cell sequencing |
| BrainSeq Phase 2 | Public processed bulk RNA-seq candidate | Pending | Need object/sample/covariate/license/OSMR mapping validation |
| Ruzicka 2024 / syn25922167 | Independent cell-resolved study | Pending | OSMR-specific supplemental result and portal access not checked |
| GSE307403 / Kwon 2026 | Spatial transcriptomics candidate | Pending | Preprint; OSMR feature coverage and metadata not yet verified |
| Yang 2026 | Exploratory OSMR variant–metabolite lead | Pending | Small EOS cohort; exact variant/statistical details need table extraction |

## Next checks before any source can be marked include

1. Freeze the formal evidence cutoff and search protocol version.
2. Retrieve and hash the actual primary papers/supplements that will support material claims.
3. Extract the exact OSMR result, effect direction, effect estimate, p-value/FDR, tested sample size, and model/cell context from each relevant source.
4. For datasets, verify the stable sample manifest, OSMR feature coverage, data matrix format, covariates, license/terms, and access class.
5. Detect overlapping cohorts and avoid treating reanalyses of one cohort as replications.
6. Only then set final inclusion decisions and populate the claim-to-source evidence matrix.

## Evidence discipline

Expression abundance is not causality. Locus association is not proof of target-gene causality. Imputed cell-type expression is not equivalent to patient-derived single-cell measurement. Predicted structures, pathway membership, docking scores, and computational network edges are not experimental confirmation. A source's inclusion in this manifest does not imply that it supports an OSMR–schizophrenia causal claim.
