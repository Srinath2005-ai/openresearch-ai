"""Streaming validation for 10x Genomics MEX feature-barcode matrices.

The validator checks Matrix Market structure and alignment with feature/barcode
label files. It does not construct a sparse matrix or perform biological analysis.
"""

from collections.abc import Iterable
from dataclasses import dataclass

import csv
import re


_INTEGER_TOKEN = re.compile(r"[0-9]+\Z")


class TenXFormatError(ValueError):
    """Raised when a 10x MEX component is malformed or inconsistent."""

    def __init__(
        self,
        message: str,
        *,
        file_name: str | None = None,
        line_number: int | None = None,
    ) -> None:
        self.message = message
        self.file_name = file_name
        self.line_number = line_number
        context: list[str] = []
        if file_name is not None:
            context.append(file_name)
        if line_number is not None:
            context.append(f"line {line_number}")
        prefix = f"[{', '.join(context)}] " if context else ""
        super().__init__(prefix + message)


@dataclass(frozen=True, slots=True)
class TenXMexSummary:
    """Structural summary of a validated 10x MEX bundle."""

    feature_count: int
    barcode_count: int
    nonzero_entries: int
    feature_type_counts: tuple[tuple[str, int], ...]

    @property
    def matrix_shape(self) -> tuple[int, int]:
        """Return matrix dimensions as (features, barcodes)."""
        return (self.feature_count, self.barcode_count)


def _validated_lines(lines: Iterable[str], file_name: str) -> Iterable[str]:
    if isinstance(lines, (str, bytes)) or not isinstance(lines, Iterable):
        raise TypeError(f"{file_name} must be an iterable of decoded text lines.")
    return lines


def _parse_nonnegative_integer(
    token: str,
    *,
    file_name: str,
    line_number: int,
    field_name: str,
) -> int:
    if not _INTEGER_TOKEN.fullmatch(token):
        raise TenXFormatError(
            f"{field_name} must be a nonnegative integer, got {token!r}.",
            file_name=file_name,
            line_number=line_number,
        )
    return int(token)


def _read_features(
    lines: Iterable[str],
    *,
    expected_count: int,
) -> tuple[int, tuple[tuple[str, int], ...]]:
    reader = csv.reader(lines, delimiter="\t", strict=True)
    seen_ids: set[str] = set()
    type_counts: dict[str, int] = {}
    feature_count = 0

    try:
        for row in reader:
            line_number = reader.line_num
            if not row:
                raise TenXFormatError(
                    "Empty feature row.",
                    file_name="features.tsv",
                    line_number=line_number,
                )
            if len(row) not in (2, 3):
                raise TenXFormatError(
                    "Feature row must contain two or three tab-separated fields.",
                    file_name="features.tsv",
                    line_number=line_number,
                )

            feature_id = row[0].strip()
            feature_name = row[1].strip()
            if line_number == 1:
                feature_id = feature_id.removeprefix("\ufeff")
            if not feature_id or not feature_name:
                raise TenXFormatError(
                    "Feature ID and feature name must be non-empty.",
                    file_name="features.tsv",
                    line_number=line_number,
                )
            if feature_id in seen_ids:
                raise TenXFormatError(
                    f"Duplicate feature ID {feature_id!r}.",
                    file_name="features.tsv",
                    line_number=line_number,
                )
            seen_ids.add(feature_id)

            if len(row) == 3:
                feature_type = row[2].strip()
                if not feature_type:
                    raise TenXFormatError(
                        "Feature type must be non-empty when the third field is present.",
                        file_name="features.tsv",
                        line_number=line_number,
                    )
            else:
                feature_type = "unspecified"
            type_counts[feature_type] = type_counts.get(feature_type, 0) + 1

            feature_count += 1
            if feature_count > expected_count:
                raise TenXFormatError(
                    f"Feature file has more than the {expected_count} rows declared by the matrix.",
                    file_name="features.tsv",
                    line_number=line_number,
                )
    except csv.Error as exc:
        raise TenXFormatError(
            f"Malformed tab-separated feature file: {exc}.",
            file_name="features.tsv",
            line_number=reader.line_num,
        ) from exc

    if feature_count != expected_count:
        raise TenXFormatError(
            f"Feature file has {feature_count} rows; matrix declares {expected_count}.",
            file_name="features.tsv",
        )

    return feature_count, tuple(sorted(type_counts.items()))


def _read_barcodes(
    lines: Iterable[str],
    *,
    expected_count: int,
) -> int:
    reader = csv.reader(lines, delimiter="\t", strict=True)
    seen_barcodes: set[str] = set()
    barcode_count = 0

    try:
        for row in reader:
            line_number = reader.line_num
            if not row:
                raise TenXFormatError(
                    "Empty barcode row.",
                    file_name="barcodes.tsv",
                    line_number=line_number,
                )
            if len(row) != 1:
                raise TenXFormatError(
                    "Barcode row must contain exactly one tab-separated field.",
                    file_name="barcodes.tsv",
                    line_number=line_number,
                )

            barcode = row[0].strip()
            if line_number == 1:
                barcode = barcode.removeprefix("\ufeff")
            if not barcode:
                raise TenXFormatError(
                    "Barcode must be non-empty.",
                    file_name="barcodes.tsv",
                    line_number=line_number,
                )
            if barcode in seen_barcodes:
                raise TenXFormatError(
                    f"Duplicate barcode {barcode!r}.",
                    file_name="barcodes.tsv",
                    line_number=line_number,
                )
            seen_barcodes.add(barcode)

            barcode_count += 1
            if barcode_count > expected_count:
                raise TenXFormatError(
                    f"Barcode file has more than the {expected_count} rows declared by the matrix.",
                    file_name="barcodes.tsv",
                    line_number=line_number,
                )
    except csv.Error as exc:
        raise TenXFormatError(
            f"Malformed tab-separated barcode file: {exc}.",
            file_name="barcodes.tsv",
            line_number=reader.line_num,
        ) from exc

    if barcode_count != expected_count:
        raise TenXFormatError(
            f"Barcode file has {barcode_count} rows; matrix declares {expected_count}.",
            file_name="barcodes.tsv",
        )

    return barcode_count


def validate_10x_mex(
    matrix_market_lines: Iterable[str],
    features_lines: Iterable[str],
    barcodes_lines: Iterable[str],
    *,
    max_nonzero_entries: int = 100_000_000,
) -> TenXMexSummary:
    """Validate a 10x sparse feature-barcode matrix without materializing it.

    Args:
        matrix_market_lines: Iterable of decoded lines from matrix.mtx or
            matrix.mtx.gz opened in text mode.
        features_lines: Iterable of decoded lines from features.tsv or its
            gzip-compressed equivalent.
        barcodes_lines: Iterable of decoded lines from barcodes.tsv or its
            gzip-compressed equivalent.
        max_nonzero_entries: Maximum number of coordinate entries permitted.

    Returns:
        Matrix dimensions, number of nonzero coordinates, and counts by feature
        type. The matrix data itself is not returned or retained.

    Raises:
        TenXFormatError: If headers, dimensions, coordinates, counts, feature rows,
            barcode rows, or cross-file dimensions are inconsistent.
        TypeError: If an input is not an iterable of decoded text lines.
        ValueError: If max_nonzero_entries is invalid.

    Notes:
        This validator supports the integer/general/coordinate Matrix Market form
        emitted for 10x count matrices. It does not accept real-valued, symmetric,
        array-format, or non-count matrices. It retains feature IDs and barcodes
        in sets to detect duplicates, so memory use scales with labels, not matrix
        nonzero entries. Duplicate matrix coordinates are not detected.
    """
    if (
        isinstance(max_nonzero_entries, bool)
        or not isinstance(max_nonzero_entries, int)
        or max_nonzero_entries < 1
    ):
        raise ValueError("max_nonzero_entries must be a positive integer.")

    matrix_lines = iter(_validated_lines(matrix_market_lines, "matrix.mtx"))
    features = _validated_lines(features_lines, "features.tsv")
    barcodes = _validated_lines(barcodes_lines, "barcodes.tsv")

    try:
        header_line = next(matrix_lines)
    except StopIteration as exc:
        raise TenXFormatError(
            "Matrix Market file is empty; header is missing.",
            file_name="matrix.mtx",
        ) from exc

    header = header_line.strip().split()
    if (
        len(header) != 5
        or header[0] != "%%MatrixMarket"
        or tuple(token.lower() for token in header[1:])
        != ("matrix", "coordinate", "integer", "general")
    ):
        raise TenXFormatError(
            "Expected '%%MatrixMarket matrix coordinate integer general'.",
            file_name="matrix.mtx",
            line_number=1,
        )

    dimensions: tuple[int, int, int] | None = None
    dimension_line_number: int | None = None
    for line_number, line in enumerate(matrix_lines, start=2):
        stripped = line.strip()
        if not stripped or stripped.startswith("%"):
            continue
        tokens = stripped.split()
        if len(tokens) != 3:
            raise TenXFormatError(
                "Dimension line must contain rows, columns, and nonzero-entry count.",
                file_name="matrix.mtx",
                line_number=line_number,
            )
        rows, columns, nonzero_entries = (
            _parse_nonnegative_integer(
                token,
                file_name="matrix.mtx",
                line_number=line_number,
                field_name=field_name,
            )
            for token, field_name in zip(
                tokens,
                ("row count", "column count", "nonzero-entry count"),
                strict=True,
            )
        )
        if rows < 1 or columns < 1 or nonzero_entries < 1:
            raise TenXFormatError(
                "Matrix dimensions and nonzero-entry count must be positive.",
                file_name="matrix.mtx",
                line_number=line_number,
            )
        if nonzero_entries > max_nonzero_entries:
            raise TenXFormatError(
                f"Matrix declares {nonzero_entries} nonzero entries, above "
                f"max_nonzero_entries={max_nonzero_entries}.",
                file_name="matrix.mtx",
                line_number=line_number,
            )
        dimensions = (rows, columns, nonzero_entries)
        dimension_line_number = line_number
        break

    if dimensions is None or dimension_line_number is None:
        raise TenXFormatError(
            "Matrix Market dimensions are missing.",
            file_name="matrix.mtx",
        )

    expected_rows, expected_columns, expected_entries = dimensions
    observed_entries = 0

    for line_number, line in enumerate(
        matrix_lines,
        start=dimension_line_number + 1,
    ):
        stripped = line.strip()
        if not stripped or stripped.startswith("%"):
            continue
        tokens = stripped.split()
        if len(tokens) != 3:
            raise TenXFormatError(
                "Coordinate entry must contain row index, column index, and count.",
                file_name="matrix.mtx",
                line_number=line_number,
            )

        row_index, column_index, count = (
            _parse_nonnegative_integer(
                token,
                file_name="matrix.mtx",
                line_number=line_number,
                field_name=field_name,
            )
            for token, field_name in zip(
                tokens,
                ("row index", "column index", "count"),
                strict=True,
            )
        )
        if not 1 <= row_index <= expected_rows:
            raise TenXFormatError(
                f"Row index {row_index} is outside 1..{expected_rows}.",
                file_name="matrix.mtx",
                line_number=line_number,
            )
        if not 1 <= column_index <= expected_columns:
            raise TenXFormatError(
                f"Column index {column_index} is outside 1..{expected_columns}.",
                file_name="matrix.mtx",
                line_number=line_number,
            )
        if count < 1:
            raise TenXFormatError(
                "Stored count values must be positive integers.",
                file_name="matrix.mtx",
                line_number=line_number,
            )

        observed_entries += 1
        if observed_entries > expected_entries:
            raise TenXFormatError(
                "Matrix contains more coordinate entries than declared.",
                file_name="matrix.mtx",
                line_number=line_number,
            )

    if observed_entries != expected_entries:
        raise TenXFormatError(
            f"Matrix declares {expected_entries} coordinate entries but contains "
            f"{observed_entries}.",
            file_name="matrix.mtx",
        )

    feature_count, feature_type_counts = _read_features(
        features,
        expected_count=expected_rows,
    )
    barcode_count = _read_barcodes(
        barcodes,
        expected_count=expected_columns,
    )

    return TenXMexSummary(
        feature_count=feature_count,
        barcode_count=barcode_count,
        nonzero_entries=observed_entries,
        feature_type_counts=feature_type_counts,
    )
