"""Tests for streaming validation of 10x MEX feature-barcode bundles."""

import gzip
import io

import pytest

from openresearch.validation.tenx import TenXFormatError, validate_10x_mex


MATRIX = (
    "%%MatrixMarket matrix coordinate integer general\n"
    "% a small test matrix\n"
    "3 2 3\n"
    "1 1 1\n"
    "2 1 5\n"
    "3 2 7\n"
)
FEATURES = (
    "ENSG1\tOSMR\tGene Expression\n"
    "ENSG2\tLIFR\tGene Expression\n"
    "ENSG3\tCD3\tAntibody Capture\n"
)
BARCODES = "AAAC-1\nAAAG-1\n"


def _validate(
    matrix: str = MATRIX,
    features: str = FEATURES,
    barcodes: str = BARCODES,
    **kwargs: object,
):
    return validate_10x_mex(
        io.StringIO(matrix),
        io.StringIO(features),
        io.StringIO(barcodes),
        **kwargs,
    )


def test_validates_matrix_dimensions_and_feature_barcode_alignment() -> None:
    summary = _validate()

    assert summary.matrix_shape == (3, 2)
    assert summary.feature_count == 3
    assert summary.barcode_count == 2
    assert summary.nonzero_entries == 3
    assert summary.feature_type_counts == (
        ("Antibody Capture", 1),
        ("Gene Expression", 2),
    )


def test_accepts_two_column_legacy_feature_file() -> None:
    summary = _validate(
        features="ENSG1\tOSMR\nENSG2\tLIFR\nENSG3\tCD3\n",
    )

    assert summary.feature_type_counts == (("unspecified", 3),)


def test_accepts_gzipped_10x_components_as_text_streams() -> None:
    matrix_bytes = gzip.compress(MATRIX.encode("utf-8"))
    features_bytes = gzip.compress(FEATURES.encode("utf-8"))
    barcodes_bytes = gzip.compress(BARCODES.encode("utf-8"))

    with (
        gzip.open(io.BytesIO(matrix_bytes), "rt", encoding="utf-8", newline="") as matrix,
        gzip.open(io.BytesIO(features_bytes), "rt", encoding="utf-8", newline="") as features,
        gzip.open(io.BytesIO(barcodes_bytes), "rt", encoding="utf-8", newline="") as barcodes,
    ):
        summary = validate_10x_mex(matrix, features, barcodes)

    assert summary.matrix_shape == (3, 2)
    assert summary.nonzero_entries == 3


@pytest.mark.parametrize(
    ("matrix", "message"),
    [
        ("", "header is missing"),
        ("%%MatrixMarket matrix array integer general\n", "Expected"),
        ("%%MatrixMarket matrix coordinate real general\n", "Expected"),
        ("%%MatrixMarket matrix coordinate integer symmetric\n", "Expected"),
        (
            "%%MatrixMarket matrix coordinate integer general\n% comment\n",
            "dimensions are missing",
        ),
        (
            "%%MatrixMarket matrix coordinate integer general\n3 2\n",
            "Dimension line must contain",
        ),
    ],
)
def test_rejects_invalid_matrix_market_headers_and_dimensions(
    matrix: str,
    message: str,
) -> None:
    with pytest.raises(TenXFormatError, match=message):
        _validate(matrix=matrix)


@pytest.mark.parametrize(
    ("matrix", "message"),
    [
        (
            "%%MatrixMarket matrix coordinate integer general\n3 2 1\n0 1 3\n",
            "Row index 0 is outside",
        ),
        (
            "%%MatrixMarket matrix coordinate integer general\n3 2 1\n4 1 3\n",
            "Row index 4 is outside",
        ),
        (
            "%%MatrixMarket matrix coordinate integer general\n3 2 1\n1 3 3\n",
            "Column index 3 is outside",
        ),
        (
            "%%MatrixMarket matrix coordinate integer general\n3 2 1\n1 1 0\n",
            "count values must be positive",
        ),
        (
            "%%MatrixMarket matrix coordinate integer general\n3 2 1\n1 1 -1\n",
            "nonnegative integer",
        ),
        (
            "%%MatrixMarket matrix coordinate integer general\n3 2 1\n1 1 1.0\n",
            "nonnegative integer",
        ),
        (
            "%%MatrixMarket matrix coordinate integer general\n3 2 2\n1 1 1\n",
            "contains 1",
        ),
        (
            "%%MatrixMarket matrix coordinate integer general\n3 2 1\n1 1 1\n2 2 1\n",
            "more coordinate entries",
        ),
    ],
)
def test_rejects_invalid_matrix_coordinates_and_counts(
    matrix: str,
    message: str,
) -> None:
    with pytest.raises(TenXFormatError, match=message):
        _validate(matrix=matrix)


def test_rejects_feature_and_barcode_dimension_mismatches() -> None:
    with pytest.raises(TenXFormatError, match="Feature file has 2 rows"):
        _validate(features="ENSG1\tOSMR\nENSG2\tLIFR\n")

    with pytest.raises(TenXFormatError, match="Barcode file has 1 rows"):
        _validate(barcodes="AAAC-1\n")


def test_rejects_duplicate_feature_ids_and_barcodes() -> None:
    with pytest.raises(TenXFormatError, match="Duplicate feature ID"):
        _validate(
            features=(
                "ENSG1\tOSMR\tGene Expression\n"
                "ENSG1\tLIFR\tGene Expression\n"
                "ENSG3\tCD3\tAntibody Capture\n"
            )
        )

    with pytest.raises(TenXFormatError, match="Duplicate barcode"):
        _validate(barcodes="AAAC-1\nAAAC-1\n")


def test_rejects_invalid_feature_and_barcode_rows() -> None:
    with pytest.raises(TenXFormatError, match="two or three"):
        _validate(features="ENSG1\tOSMR\tGene Expression\tEXTRA\n")

    with pytest.raises(TenXFormatError, match="Feature ID and feature name"):
        _validate(features="\tOSMR\tGene Expression\n")

    with pytest.raises(TenXFormatError, match="Empty barcode row"):
        _validate(barcodes="\nAAAG-1\n")


def test_enforces_nonzero_entry_limit_and_validates_option() -> None:
    with pytest.raises(TenXFormatError, match="above max_nonzero_entries=2"):
        _validate(max_nonzero_entries=2)

    with pytest.raises(ValueError, match="positive integer"):
        _validate(max_nonzero_entries=True)


def test_accepts_single_pass_iterators() -> None:
    summary = validate_10x_mex(
        iter(MATRIX.splitlines(keepends=True)),
        iter(FEATURES.splitlines(keepends=True)),
        iter(BARCODES.splitlines(keepends=True)),
    )

    assert summary.nonzero_entries == 3


def test_rejects_string_instead_of_line_iterable() -> None:
    with pytest.raises(TypeError, match="iterable of decoded text lines"):
        validate_10x_mex(MATRIX, io.StringIO(FEATURES), io.StringIO(BARCODES))  # type: ignore[arg-type]
