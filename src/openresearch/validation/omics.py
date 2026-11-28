"""Validation for feature-by-sample expression matrices and sample metadata.

This module validates tabular structure and declared numeric value constraints. It
does not infer normalization, study design, gene identity, or biological validity.
"""

import csv
import io
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum


class ExpressionValueKind(StrEnum):
    """Numeric constraints declared by the data provider or analysis plan."""

    INTEGER_COUNTS = "integer_counts"
    NONNEGATIVE_ABUNDANCE = "nonnegative_abundance"
    CONTINUOUS = "continuous"


class OmicsFormatError(ValueError):
    """Raised when an expression matrix or sample metadata table is invalid."""

    def __init__(
        self,
        message: str,
        *,
        line_number: int | None = None,
        feature_id: str | None = None,
        sample_id: str | None = None,
        column_name: str | None = None,
    ) -> None:
        self.message = message
        self.line_number = line_number
        self.feature_id = feature_id
        self.sample_id = sample_id
        self.column_name = column_name
        super().__init__(self.__str__())

    def __str__(self) -> str:
        context: list[str] = []
        if self.line_number is not None:
            context.append(f"line {self.line_number}")
        if self.feature_id is not None:
            context.append(f"feature {self.feature_id!r}")
        if self.sample_id is not None:
            context.append(f"sample {self.sample_id!r}")
        if self.column_name is not None:
            context.append(f"column {self.column_name!r}")
        prefix = f"[{', '.join(context)}] " if context else ""
        return f"{prefix}{self.message}"


@dataclass(frozen=True, slots=True)
class ExpressionMatrixSummary:
    """Summary metadata from a validated feature-by-sample matrix."""

    feature_id_column: str
    sample_ids: tuple[str, ...]
    feature_count: int
    value_kind: ExpressionValueKind
    minimum_value: str
    maximum_value: str
    zero_count: int
    negative_count: int
    numeric_cell_count: int

    @property
    def sample_count(self) -> int:
        """Return the number of sample columns."""
        return len(self.sample_ids)


@dataclass(frozen=True, slots=True)
class SampleMetadataSummary:
    """Summary of a metadata table aligned to an expression matrix."""

    sample_id_column: str
    sample_ids: tuple[str, ...]
    columns: tuple[str, ...]

    @property
    def sample_count(self) -> int:
        """Return the number of metadata rows."""
        return len(self.sample_ids)


def _validate_delimiter(delimiter: str) -> None:
    if not isinstance(delimiter, str) or len(delimiter) != 1:
        raise ValueError("delimiter must be a single-character string.")
    if delimiter in "\r\n":
        raise ValueError("delimiter cannot be a newline character.")


def _reader(lines: Iterable[str], delimiter: str) -> csv.reader:
    if isinstance(lines, (str, bytes)) or not isinstance(lines, Iterable):
        raise TypeError("Tabular input must be an iterable of decoded text lines.")
    _validate_delimiter(delimiter)
    return csv.reader(lines, delimiter=delimiter, strict=True)


def _normalize_string_sequence(values: Sequence[str], name: str) -> tuple[str, ...]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        raise TypeError(f"{name} must be a sequence of strings.")
    if any(not isinstance(value, str) for value in values):
        raise TypeError(f"{name} must contain only strings.")
    return tuple(value.strip() for value in values)


def _nonempty_unique_header(
    header: list[str],
    *,
    line_number: int,
) -> tuple[str, ...]:
    normalized = tuple(value.strip() for value in header)
    if normalized:
        normalized = (normalized[0].removeprefix("\ufeff"), *normalized[1:])
    if not normalized or any(not value for value in normalized):
        raise OmicsFormatError(
            "Header contains an empty column name.",
            line_number=line_number,
        )
    if len(set(normalized)) != len(normalized):
        raise OmicsFormatError(
            "Header contains duplicate column names.",
            line_number=line_number,
        )
    return normalized


def validate_expression_matrix_stream(
    lines: Iterable[str],
    *,
    value_kind: ExpressionValueKind | str,
    feature_id_column: str = "gene_id",
    delimiter: str = "\t",
    max_cells: int = 5_000_000,
) -> ExpressionMatrixSummary:
    """Validate a feature-by-sample numeric expression matrix.

    The first column contains unique feature identifiers. Every remaining column
    represents one sample. The value kind must be explicitly supplied; this
    validator never guesses the scale from numeric values.

    Args:
        lines: Iterable of decoded text lines. TSV is the default.
        value_kind: Declared numeric constraints: integer_counts,
            nonnegative_abundance, or continuous.
        feature_id_column: Expected name of the first column.
        delimiter: One-character field delimiter.
        max_cells: Maximum number of numeric feature/sample cells to inspect.

    Returns:
        A summary with ordered sample IDs and numeric quality counts.

    Raises:
        OmicsFormatError: For malformed tabular content, invalid identifiers,
            missing values, non-finite values, or values that violate the declared
            numeric constraints.
        TypeError: If lines is not an iterable of decoded text lines.
        ValueError: If options or value_kind are invalid.

    Notes:
        Rows are consumed incrementally and the function does not build or return
        a dense matrix. The caller controls the lifetime of the input stream.
    """
    if not isinstance(feature_id_column, str) or not feature_id_column.strip():
        raise ValueError("feature_id_column must be a non-empty string.")
    feature_id_column = feature_id_column.strip()

    if isinstance(max_cells, bool) or not isinstance(max_cells, int) or max_cells < 1:
        raise ValueError("max_cells must be a positive integer.")

    try:
        kind = ExpressionValueKind(value_kind)
    except ValueError as exc:
        choices = ", ".join(item.value for item in ExpressionValueKind)
        raise ValueError(f"Unsupported value_kind; expected one of: {choices}.") from exc

    reader = _reader(lines, delimiter)
    try:
        header = next(reader)
    except StopIteration as exc:
        raise OmicsFormatError("Expression matrix is empty; header is missing.") from exc
    except csv.Error as exc:
        raise OmicsFormatError(f"Malformed delimited header: {exc}.") from exc

    columns = _nonempty_unique_header(header, line_number=reader.line_num)
    if columns[0] != feature_id_column:
        raise OmicsFormatError(
            f"First column must be {feature_id_column!r}.",
            line_number=reader.line_num,
            column_name=columns[0],
        )
    if len(columns) < 2:
        raise OmicsFormatError(
            "Expression matrix must contain at least one sample column.",
            line_number=reader.line_num,
        )

    sample_ids = columns[1:]
    seen_features: set[str] = set()
    feature_count = 0
    zero_count = 0
    negative_count = 0
    numeric_cell_count = 0
    minimum: Decimal | None = None
    maximum: Decimal | None = None

    try:
        for row in reader:
            line_number = reader.line_num
            if not row:
                continue
            if len(row) != len(columns):
                raise OmicsFormatError(
                    f"Expected {len(columns)} fields but found {len(row)}.",
                    line_number=line_number,
                )

            feature_id = row[0].strip()
            if not feature_id:
                raise OmicsFormatError(
                    "Feature identifier is empty.",
                    line_number=line_number,
                    column_name=feature_id_column,
                )
            if feature_id in seen_features:
                raise OmicsFormatError(
                    "Duplicate feature identifier.",
                    line_number=line_number,
                    feature_id=feature_id,
                )
            seen_features.add(feature_id)

            if (feature_count + 1) * len(sample_ids) > max_cells:
                raise OmicsFormatError(
                    f"Matrix exceeds max_cells={max_cells}.",
                    line_number=line_number,
                    feature_id=feature_id,
                )

            for column_name, sample_id, raw_value in zip(
                columns[1:],
                sample_ids,
                row[1:],
                strict=True,
            ):
                value_text = raw_value.strip()
                if not value_text:
                    raise OmicsFormatError(
                        "Expression value is missing.",
                        line_number=line_number,
                        feature_id=feature_id,
                        sample_id=sample_id,
                        column_name=column_name,
                    )

                try:
                    value = Decimal(value_text)
                except InvalidOperation as exc:
                    raise OmicsFormatError(
                        f"Expression value {value_text!r} is not numeric.",
                        line_number=line_number,
                        feature_id=feature_id,
                        sample_id=sample_id,
                        column_name=column_name,
                    ) from exc

                if not value.is_finite():
                    raise OmicsFormatError(
                        "Expression value must be finite.",
                        line_number=line_number,
                        feature_id=feature_id,
                        sample_id=sample_id,
                        column_name=column_name,
                    )
                if kind is ExpressionValueKind.INTEGER_COUNTS and (
                    value < 0 or value != value.to_integral_value()
                ):
                    raise OmicsFormatError(
                        "Integer counts must be nonnegative whole numbers.",
                        line_number=line_number,
                        feature_id=feature_id,
                        sample_id=sample_id,
                        column_name=column_name,
                    )
                if kind is ExpressionValueKind.NONNEGATIVE_ABUNDANCE and value < 0:
                    raise OmicsFormatError(
                        "Nonnegative abundance values cannot be negative.",
                        line_number=line_number,
                        feature_id=feature_id,
                        sample_id=sample_id,
                        column_name=column_name,
                    )

                minimum = value if minimum is None or value < minimum else minimum
                maximum = value if maximum is None or value > maximum else maximum
                zero_count += value == 0
                negative_count += value < 0
                numeric_cell_count += 1

            feature_count += 1
    except csv.Error as exc:
        raise OmicsFormatError(
            f"Malformed delimited expression matrix: {exc}.",
            line_number=reader.line_num,
        ) from exc

    if feature_count == 0 or minimum is None or maximum is None:
        raise OmicsFormatError("Expression matrix contains no feature rows.")

    return ExpressionMatrixSummary(
        feature_id_column=feature_id_column,
        sample_ids=sample_ids,
        feature_count=feature_count,
        value_kind=kind,
        minimum_value=str(minimum),
        maximum_value=str(maximum),
        zero_count=zero_count,
        negative_count=negative_count,
        numeric_cell_count=numeric_cell_count,
    )


def validate_expression_matrix(
    text: str,
    *,
    value_kind: ExpressionValueKind | str,
    feature_id_column: str = "gene_id",
    delimiter: str = "\t",
    max_cells: int = 5_000_000,
) -> ExpressionMatrixSummary:
    """Validate a complete decoded text string using the streaming implementation.

    Prefer :func:`validate_expression_matrix_stream` for files or large inputs.
    """
    if not isinstance(text, str):
        raise TypeError("Tabular input must be decoded text.")
    return validate_expression_matrix_stream(
        io.StringIO(text, newline=""),
        value_kind=value_kind,
        feature_id_column=feature_id_column,
        delimiter=delimiter,
        max_cells=max_cells,
    )


def validate_sample_metadata_stream(
    lines: Iterable[str],
    expected_sample_ids: Sequence[str],
    *,
    sample_id_column: str = "sample_id",
    required_columns: Sequence[str] = (),
    delimiter: str = "\t",
) -> SampleMetadataSummary:
    """Validate sample metadata and require exact alignment to matrix samples.

    Metadata row order may differ from matrix column order. Alignment is checked
    using unique sample identifiers; the returned identifiers preserve metadata
    file order.

    Required columns must exist and contain a non-empty value for every sample.
    Other metadata columns may contain missing values.
    """
    expected = _normalize_string_sequence(expected_sample_ids, "expected_sample_ids")
    if not expected or any(not sample_id for sample_id in expected):
        raise ValueError("expected_sample_ids must contain non-empty sample IDs.")
    if len(set(expected)) != len(expected):
        raise ValueError("expected_sample_ids contains duplicates.")

    if not isinstance(sample_id_column, str) or not sample_id_column.strip():
        raise ValueError("sample_id_column must be a non-empty string.")
    sample_id_column = sample_id_column.strip()

    required = _normalize_string_sequence(required_columns, "required_columns")
    if any(not column for column in required):
        raise ValueError("required_columns cannot contain empty names.")
    if len(set(required)) != len(required):
        raise ValueError("required_columns contains duplicate names.")

    reader = _reader(lines, delimiter)
    try:
        header = next(reader)
    except StopIteration as exc:
        raise OmicsFormatError("Sample metadata is empty; header is missing.") from exc
    except csv.Error as exc:
        raise OmicsFormatError(f"Malformed metadata header: {exc}.") from exc

    columns = _nonempty_unique_header(header, line_number=reader.line_num)
    if sample_id_column not in columns:
        raise OmicsFormatError(
            f"Required sample ID column {sample_id_column!r} is missing.",
            line_number=reader.line_num,
        )
    missing_columns = sorted(set(required) - set(columns))
    if missing_columns:
        raise OmicsFormatError(
            f"Required metadata columns are missing: {', '.join(missing_columns)}.",
            line_number=reader.line_num,
        )

    sample_index = columns.index(sample_id_column)
    required_indices = tuple(columns.index(column) for column in required)
    seen_samples: set[str] = set()
    sample_ids: list[str] = []

    try:
        for row in reader:
            line_number = reader.line_num
            if not row:
                continue
            if len(row) != len(columns):
                raise OmicsFormatError(
                    f"Expected {len(columns)} fields but found {len(row)}.",
                    line_number=line_number,
                )

            sample_id = row[sample_index].strip()
            if not sample_id:
                raise OmicsFormatError(
                    "Sample identifier is empty.",
                    line_number=line_number,
                    column_name=sample_id_column,
                )
            if sample_id in seen_samples:
                raise OmicsFormatError(
                    "Duplicate sample identifier.",
                    line_number=line_number,
                    sample_id=sample_id,
                    column_name=sample_id_column,
                )
            seen_samples.add(sample_id)
            sample_ids.append(sample_id)

            for column_name, column_index in zip(
                required,
                required_indices,
                strict=True,
            ):
                if not row[column_index].strip():
                    raise OmicsFormatError(
                        "Required metadata value is missing.",
                        line_number=line_number,
                        sample_id=sample_id,
                        column_name=column_name,
                    )
    except csv.Error as exc:
        raise OmicsFormatError(
            f"Malformed sample metadata: {exc}.",
            line_number=reader.line_num,
        ) from exc

    if not sample_ids:
        raise OmicsFormatError("Sample metadata contains no data rows.")

    actual_set = set(sample_ids)
    expected_set = set(expected)
    missing = sorted(expected_set - actual_set)
    extra = sorted(actual_set - expected_set)
    if missing or extra:
        details: list[str] = []
        if missing:
            details.append(f"missing expected samples: {', '.join(missing)}")
        if extra:
            details.append(f"unexpected samples: {', '.join(extra)}")
        raise OmicsFormatError("Sample metadata does not align: " + "; ".join(details) + ".")

    return SampleMetadataSummary(
        sample_id_column=sample_id_column,
        sample_ids=tuple(sample_ids),
        columns=columns,
    )


def validate_sample_metadata(
    text: str,
    expected_sample_ids: Sequence[str],
    *,
    sample_id_column: str = "sample_id",
    required_columns: Sequence[str] = (),
    delimiter: str = "\t",
) -> SampleMetadataSummary:
    """Validate complete decoded metadata text using the streaming implementation.

    Prefer :func:`validate_sample_metadata_stream` for files or large inputs.
    """
    if not isinstance(text, str):
        raise TypeError("Tabular input must be decoded text.")
    return validate_sample_metadata_stream(
        io.StringIO(text, newline=""),
        expected_sample_ids,
        sample_id_column=sample_id_column,
        required_columns=required_columns,
        delimiter=delimiter,
    )
