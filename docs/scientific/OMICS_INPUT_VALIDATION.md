# Omics input validation

This module validates the shape and declared numeric constraints of modest-sized expression matrices and checks sample metadata alignment. It is an input gate, not a differential-expression pipeline.

## Expression matrix

Use a feature-by-sample table: one feature identifier column followed by one column per sample. TSV is the default delimiter.

    from openresearch.validation.omics import validate_expression_matrix

    summary = validate_expression_matrix(
        expression_tsv,
        value_kind="integer_counts",
        feature_id_column="gene_id",
    )

The caller must declare one of:

- `integer_counts`: finite, nonnegative whole numbers.
- `nonnegative_abundance`: finite, nonnegative numeric values; decimals are allowed.
- `continuous`: any finite numeric value, including negatives.

Do not infer the data scale from the observed values. Integer-looking normalized values are not necessarily raw counts, and decimal values are not necessarily TPM. The declared value kind validates numeric constraints only; it does not establish the actual quantification method or whether a matrix is suitable for a particular statistical model.

The validator checks a unique, nonempty sample header; unique feature IDs; row widths; finite numeric cells; missing values; scale constraints; and a configurable upper bound on numeric cells. It processes one row at a time and returns a summary instead of a dense matrix.

## Sample metadata

Use `validate_sample_metadata` to validate sample identifiers and required design variables against the expression matrix's sample IDs. The row order may differ, but the identifier sets must match exactly. Specify essential columns (for example, condition and batch) as required so missing values are not silently accepted.

## Current boundaries

- Inputs are decoded text and held in memory; this is not a streaming parser for huge matrices.
- Feature identifiers are checked for presence and uniqueness, not resolved to a genome annotation release.
- No automatic matrix transposition, missing-value imputation, normalization, batch correction, covariate selection, or differential-expression testing is performed.
- The validator cannot judge whether the cohort, tissue, contrasts, covariates, or statistical design are scientifically appropriate.
- File provenance, accession, license, checksums, and raw/processed status must be recorded separately in the benchmark source/data manifest.
