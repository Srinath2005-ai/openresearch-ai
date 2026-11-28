# 10x Genomics MEX validation

The 10x MEX feature-barcode matrix is a sparse count matrix represented by three files:

- matrix.mtx.gz: Matrix Market coordinate matrix; rows are features and columns are barcodes or spots.
- features.tsv.gz: feature ID, feature name, and (in current 10x outputs) feature type.
- barcodes.tsv.gz: one barcode per matrix column.

This matches the 10x Genomics MEX and Space Ranger output conventions. See the official Cell Ranger MEX format at https://www.10xgenomics.com/support/software/cell-ranger/latest/analysis/cr-outputs-mex-matrices and Space Ranger feature-barcode matrices at https://www.10xgenomics.com/support/software/space-ranger/latest/analysis/outputs/space-ranger-feature-barcode-matrices.

## Validate a compressed MEX bundle

The validator uses only the Python standard library. It accepts text streams, so gzip decompression is incremental:

    import gzip
    from pathlib import Path

    from openresearch.validation.tenx import validate_10x_mex

    matrix_dir = Path("sample/filtered_feature_bc_matrix")
    with (
        gzip.open(matrix_dir / "matrix.mtx.gz", "rt", encoding="utf-8", newline="") as matrix,
        gzip.open(matrix_dir / "features.tsv.gz", "rt", encoding="utf-8", newline="") as features,
        gzip.open(matrix_dir / "barcodes.tsv.gz", "rt", encoding="utf-8", newline="") as barcodes,
    ):
        summary = validate_10x_mex(matrix, features, barcodes)

    print(summary.matrix_shape, summary.nonzero_entries, summary.feature_type_counts)

It verifies that the Matrix Market header is matrix/coordinate/integer/general, dimensions and declared nonzero counts, positive integer values, one-based coordinate bounds, unique nonempty feature IDs and barcodes, and exact feature/barcode row counts against matrix dimensions. The sparse matrix is never materialized.

## Boundaries

- Only integer/general/coordinate count matrices are accepted. Real-valued, array-format, symmetric, and probe-level matrices require a separately specified validator.
- Duplicate matrix coordinates are not detected.
- Feature IDs are checked for uniqueness and alignment, not resolved to a particular genome annotation release.
- The validator does not establish OSMR feature presence, assay sensitivity, tissue quality, sample independence, biological validity, or differential expression.
- Feature IDs and barcodes are retained in sets for duplicate checks, so memory use scales with the number of labels. Matrix coordinate values are streamed.
- Structural validation does not replace file checksums, source accession recording, license review, or sample-level provenance.
