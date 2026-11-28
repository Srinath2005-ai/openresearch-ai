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

For larger files, use the streaming API and pass an open text stream. The file should be opened with UTF-8 decoding and `newline=""` so the CSV parser can handle record boundaries correctly:

    from pathlib import Path
    from openresearch.validation.omics import validate_expression_matrix_stream

    with Path("counts.tsv").open("r", encoding="utf-8", newline="") as handle:
        summary = validate_expression_matrix_stream(
            handle,
            value_kind="integer_counts",
        )

The streaming function consumes the iterable once and does not retain the matrix values. It does retain feature identifiers for duplicate detection and sample identifiers for the column summary, so memory still grows with the number of features and samples. The text-string convenience function remains useful for small inputs but holds the full source string in memory.

## Sample metadata

Use `validate_sample_metadata` to validate sample identifiers and required design variables against the expression matrix's sample IDs. The row order may differ, but the identifier sets must match exactly. Specify essential columns (for example, condition and batch) as required so missing values are not silently accepted. For large metadata files, use `validate_sample_metadata_stream` with an open text stream and the same UTF-8/newline settings.

## Current boundaries

- The text-string convenience functions hold their input string in memory. Streaming functions consume one row at a time, but retain IDs for duplicate and sample-alignment checks.
- Feature identifiers are checked for presence and uniqueness, not resolved to a genome annotation release.
- No automatic matrix transposition, missing-value imputation, normalization, batch correction, covariate selection, or differential-expression testing is performed.
- The validator cannot judge whether the cohort, tissue, contrasts, covariates, or statistical design are scientifically appropriate.
- File provenance, accession, license, checksums, and raw/processed status must be recorded separately in the benchmark source/data manifest.
