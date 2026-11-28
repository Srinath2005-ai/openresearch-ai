"""Tests for expression matrix and sample metadata validation."""

import pytest

from openresearch.validation.omics import (
    ExpressionValueKind,
    OmicsFormatError,
    validate_expression_matrix,
    validate_expression_matrix_stream,
    validate_sample_metadata,
    validate_sample_metadata_stream,
)


def test_validates_integer_count_matrix_and_returns_summary() -> None:
    matrix = "gene_id\tS1\tS2\nENSG1\t0\t12\nENSG2\t5\t3\n"

    summary = validate_expression_matrix(
        matrix,
        value_kind=ExpressionValueKind.INTEGER_COUNTS,
    )

    assert summary.feature_count == 2
    assert summary.sample_count == 2
    assert summary.sample_ids == ("S1", "S2")
    assert summary.minimum_value == "0"
    assert summary.maximum_value == "12"
    assert summary.zero_count == 1
    assert summary.negative_count == 0
    assert summary.numeric_cell_count == 4


def test_nonnegative_abundance_accepts_decimal_values() -> None:
    summary = validate_expression_matrix(
        "gene_id\tS1\tS2\nGENE_A\t0.25\t3.75\n",
        value_kind="nonnegative_abundance",
    )

    assert summary.minimum_value == "0.25"
    assert summary.maximum_value == "3.75"
    assert summary.value_kind is ExpressionValueKind.NONNEGATIVE_ABUNDANCE


def test_continuous_values_can_be_negative() -> None:
    summary = validate_expression_matrix(
        "gene_id\tS1\tS2\nGENE_A\t-1.5\t0.25\n",
        value_kind="continuous",
    )

    assert summary.minimum_value == "-1.5"
    assert summary.negative_count == 1


@pytest.mark.parametrize(
    ("matrix", "kind", "message"),
    [
        ("gene_id\tS1\nG1\t-1\n", "integer_counts", "nonnegative whole numbers"),
        ("gene_id\tS1\nG1\t1.5\n", "integer_counts", "nonnegative whole numbers"),
        ("gene_id\tS1\nG1\t-0.1\n", "nonnegative_abundance", "cannot be negative"),
        ("gene_id\tS1\nG1\tNaN\n", "continuous", "must be finite"),
        ("gene_id\tS1\nG1\tInfinity\n", "continuous", "must be finite"),
        ("gene_id\tS1\nG1\tabc\n", "continuous", "not numeric"),
        ("gene_id\tS1\nG1\t\n", "continuous", "is missing"),
    ],
)
def test_rejects_invalid_expression_values(
    matrix: str,
    kind: str,
    message: str,
) -> None:
    with pytest.raises(OmicsFormatError, match=message):
        validate_expression_matrix(matrix, value_kind=kind)


@pytest.mark.parametrize(
    ("matrix", "message"),
    [
        ("", "header is missing"),
        ("id\tS1\nG1\t1\n", "First column must be 'gene_id'"),
        ("gene_id\tS1\tS1\nG1\t1\t2\n", "duplicate column names"),
        ("gene_id\tS1\nG1\t1\nG1\t2\n", "Duplicate feature identifier"),
        ("gene_id\tS1\n\t1\n", "Feature identifier is empty"),
        ("gene_id\tS1\tS2\nG1\t1\n", "Expected 3 fields but found 2"),
        ("gene_id\tS1\n", "no feature rows"),
    ],
)
def test_rejects_invalid_expression_matrix_structure(matrix: str, message: str) -> None:
    with pytest.raises(OmicsFormatError, match=message):
        validate_expression_matrix(matrix, value_kind="integer_counts")


def test_expression_matrix_reports_cell_context() -> None:
    with pytest.raises(OmicsFormatError) as error:
        validate_expression_matrix(
            "gene_id\tS1\tS2\nGENE1\t1\tmissing\n",
            value_kind="integer_counts",
        )

    assert error.value.line_number == 2
    assert error.value.feature_id == "GENE1"
    assert error.value.sample_id == "S2"
    assert error.value.column_name == "S2"


def test_enforces_matrix_size_limit() -> None:
    with pytest.raises(OmicsFormatError, match="exceeds max_cells=2"):
        validate_expression_matrix(
            "gene_id\tS1\tS2\nG1\t1\t2\nG2\t3\t4\n",
            value_kind="integer_counts",
            max_cells=2,
        )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"value_kind": "unknown"},
        {"value_kind": "integer_counts", "max_cells": 0},
        {"value_kind": "integer_counts", "max_cells": True},
        {"value_kind": "integer_counts", "delimiter": "::"},
        {"value_kind": "integer_counts", "feature_id_column": ""},
    ],
)
def test_rejects_invalid_expression_matrix_options(kwargs: dict[str, object]) -> None:
    with pytest.raises((TypeError, ValueError)):
        validate_expression_matrix("gene_id\tS1\nG1\t1\n", **kwargs)  # type: ignore[arg-type]


def test_validates_metadata_and_aligns_sample_ids_independent_of_order() -> None:
    metadata = "sample_id\tcondition\tbatch\nS2\tcase\tB1\nS1\tcontrol\tB1\n"

    summary = validate_sample_metadata(
        metadata,
        expected_sample_ids=("S1", "S2"),
        required_columns=("condition", "batch"),
    )

    assert summary.sample_count == 2
    assert summary.sample_ids == ("S2", "S1")
    assert summary.columns == ("sample_id", "condition", "batch")


def test_metadata_requires_exact_sample_id_set() -> None:
    with pytest.raises(OmicsFormatError, match="missing expected samples: S2"):
        validate_sample_metadata(
            "sample_id\tcondition\nS1\tcase\n",
            expected_sample_ids=("S1", "S2"),
            required_columns=("condition",),
        )

    with pytest.raises(OmicsFormatError, match="unexpected samples: S3"):
        validate_sample_metadata(
            "sample_id\tcondition\nS1\tcase\nS3\tcontrol\n",
            expected_sample_ids=("S1",),
            required_columns=("condition",),
        )


def test_rejects_duplicate_or_empty_metadata_sample_ids() -> None:
    with pytest.raises(OmicsFormatError, match="Duplicate sample identifier"):
        validate_sample_metadata(
            "sample_id\tcondition\nS1\tcase\nS1\tcontrol\n",
            expected_sample_ids=("S1",),
        )

    with pytest.raises(OmicsFormatError, match="Sample identifier is empty"):
        validate_sample_metadata(
            "sample_id\tcondition\n\tcase\n",
            expected_sample_ids=("S1",),
        )


def test_metadata_requires_columns_and_nonempty_required_values() -> None:
    with pytest.raises(OmicsFormatError, match="Required metadata columns are missing"):
        validate_sample_metadata(
            "sample_id\tbatch\nS1\tB1\n",
            expected_sample_ids=("S1",),
            required_columns=("condition",),
        )

    with pytest.raises(OmicsFormatError, match="Required metadata value is missing"):
        validate_sample_metadata(
            "sample_id\tcondition\nS1\t\n",
            expected_sample_ids=("S1",),
            required_columns=("condition",),
        )


@pytest.mark.parametrize(
    "metadata",
    [
        "",
        "sample_id\tcondition\n",
        "sample_id\tsample_id\nS1\tS1\n",
        "sample_id\tcondition\nS1\n",
    ],
)
def test_rejects_invalid_metadata_structure(metadata: str) -> None:
    with pytest.raises(OmicsFormatError):
        validate_sample_metadata(
            metadata,
            expected_sample_ids=("S1",),
        )


def test_rejects_invalid_metadata_options() -> None:
    with pytest.raises(ValueError, match="expected_sample_ids contains duplicates"):
        validate_sample_metadata(
            "sample_id\nS1\n",
            expected_sample_ids=("S1", "S1"),
        )

    with pytest.raises(ValueError, match="non-empty sample IDs"):
        validate_sample_metadata(
            "sample_id\nS1\n",
            expected_sample_ids=("",),
        )

    with pytest.raises(ValueError, match="duplicate names"):
        validate_sample_metadata(
            "sample_id\tcondition\nS1\tcase\n",
            expected_sample_ids=("S1",),
            required_columns=("condition", "condition"),
        )



def test_expression_stream_consumes_a_single_pass_iterator() -> None:
    lines = iter(
        [
            "gene_id\tS1\tS2\n",
            "GENE1\t0\t4\n",
            "GENE2\t5\t9\n",
        ]
    )

    summary = validate_expression_matrix_stream(
        lines,
        value_kind="integer_counts",
    )

    assert summary.feature_count == 2
    assert summary.sample_ids == ("S1", "S2")
    assert summary.numeric_cell_count == 4


def test_metadata_stream_consumes_a_single_pass_iterator() -> None:
    lines = iter(
        [
            "sample_id\tcondition\n",
            "S2\tcase\n",
            "S1\tcontrol\n",
        ]
    )

    summary = validate_sample_metadata_stream(
        lines,
        expected_sample_ids=("S1", "S2"),
        required_columns=("condition",),
    )

    assert summary.sample_ids == ("S2", "S1")
    assert summary.sample_count == 2


def test_expression_stream_accepts_utf8_bom_in_first_header_column() -> None:
    summary = validate_expression_matrix_stream(
        iter(["\ufeffgene_id\tS1\n", "GENE1\t1\n"]),
        value_kind="integer_counts",
    )

    assert summary.feature_id_column == "gene_id"


def test_metadata_identifier_arguments_must_contain_strings() -> None:
    with pytest.raises(TypeError, match="only strings"):
        validate_sample_metadata(
            "sample_id\nS1\n",
            expected_sample_ids=("S1", 7),  # type: ignore[arg-type]
        )

    with pytest.raises(TypeError, match="only strings"):
        validate_sample_metadata(
            "sample_id\tcondition\nS1\tcase\n",
            expected_sample_ids=("S1",),
            required_columns=("condition", 7),  # type: ignore[arg-type]
        )
