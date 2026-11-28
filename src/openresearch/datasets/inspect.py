"""Bounded, streaming inspection for GEO Series Matrix files."""

from __future__ import annotations

import csv
import gzip
import math
from pathlib import Path

from openresearch.contracts.datasets import GeoSeriesMatrixInspection


class GeoInspectionError(RuntimeError):
    """Raised when a GEO Series Matrix cannot be safely inspected."""


def inspect_geo_series_matrix(
    path: str | Path,
    *,
    accession: str,
    max_uncompressed_bytes: int = 1_000_000_000,
    max_rows: int = 2_000_000,
    max_samples: int = 2_000,
) -> GeoSeriesMatrixInspection:
    """Inspect metadata and expression-cell shape without loading the matrix into memory.

    This is a structural/data-type heuristic, not a scientific quality assessment.
    An integer-valued matrix is not sufficient evidence that it contains raw counts.
    """
    source = Path(path).expanduser().resolve()
    if not source.is_file() or source.suffix.lower() != ".gz":
        raise ValueError("A local compressed GEO Series Matrix (.gz) file is required")
    if max_uncompressed_bytes < 1 or max_rows < 1 or max_samples < 1:
        raise ValueError("Inspection limits must be positive")

    title: str | None = None
    sample_titles: list[str] = []
    sample_accessions: list[str] = []
    organisms: list[str] = []
    platform_ids: list[str] = []
    gene_rows = 0
    malformed_rows = 0
    duplicate_feature_ids = 0
    missing_numeric_cells = 0
    numeric_cells = 0
    non_numeric_cells = 0
    non_negative_integer_cells = 0
    negative_numeric_cells = 0
    uncompressed_bytes = 0
    seen_features: set[str] = set()
    sample_count = 0
    table_started = False
    table_ended = False
    warnings: list[str] = []

    try:
        with gzip.open(
            source,
            "rt",
            encoding="utf-8-sig",
            errors="replace",
            newline="",
        ) as handle:
            for _line_number, line in enumerate(handle, start=1):
                uncompressed_bytes += len(line.encode("utf-8", errors="replace"))
                if uncompressed_bytes > max_uncompressed_bytes:
                    raise GeoInspectionError(
                        "Uncompressed Series Matrix exceeds configured inspection limit"
                    )
                stripped = line.strip()
                if not stripped:
                    continue
                if stripped.startswith("!series_matrix_table_begin"):
                    table_started = True
                    row = next(csv.reader([line], delimiter="\t", quotechar='"'))
                    sample_count = max(0, len(row) - 1)
                    if sample_count > max_samples:
                        raise GeoInspectionError(
                            f"Series Matrix has {sample_count} samples; limit is {max_samples}"
                        )
                    if sample_count == 0:
                        raise GeoInspectionError("Expression table header has no sample columns")
                    continue
                if stripped.startswith("!series_matrix_table_end"):
                    table_ended = True
                    break

                if not table_started:
                    if not stripped.startswith("!"):
                        continue
                    try:
                        metadata_row = next(csv.reader([line], delimiter="\t", quotechar='"'))
                    except csv.Error:
                        continue
                    if not metadata_row:
                        continue
                    tag = metadata_row[0]
                    values = [value.strip() for value in metadata_row[1:] if value.strip()]
                    if tag == "!Series_title" and values:
                        title = values[0]
                    elif tag == "!Sample_title":
                        sample_titles = values
                    elif tag == "!Sample_geo_accession":
                        sample_accessions = values
                    elif tag == "!Sample_organism_ch1":
                        organisms = values
                    elif tag == "!Sample_platform_id":
                        platform_ids = sorted(set(values))
                    continue

                gene_rows += 1
                if gene_rows > max_rows:
                    raise GeoInspectionError(
                        f"Series Matrix exceeds configured row limit ({max_rows})"
                    )
                try:
                    cells = next(csv.reader([line], delimiter="\t", quotechar='"'))
                except csv.Error:
                    malformed_rows += 1
                    continue
                if len(cells) != sample_count + 1:
                    malformed_rows += 1
                    missing_numeric_cells += max(0, sample_count - max(0, len(cells) - 1))
                    continue
                feature_id = cells[0].strip()
                if not feature_id or feature_id.lower() in {"na", "null", "nan"}:
                    malformed_rows += 1
                elif feature_id in seen_features:
                    duplicate_feature_ids += 1
                else:
                    seen_features.add(feature_id)

                for raw_value in cells[1:]:
                    value = raw_value.strip()
                    if not value or value.lower() in {"na", "null", "nan"}:
                        missing_numeric_cells += 1
                        continue
                    try:
                        number = float(value)
                    except ValueError:
                        non_numeric_cells += 1
                        continue
                    if not math.isfinite(number):
                        non_numeric_cells += 1
                        continue
                    numeric_cells += 1
                    if number < 0:
                        negative_numeric_cells += 1
                    if number >= 0 and number.is_integer():
                        non_negative_integer_cells += 1
    except GeoInspectionError:
        raise
    except (OSError, EOFError, gzip.BadGzipFile, UnicodeError) as exc:
        raise GeoInspectionError("Could not read a valid GEO Series Matrix gzip file") from exc

    if not table_started:
        raise GeoInspectionError("GEO file does not contain !series_matrix_table_begin")
    if gene_rows == 0:
        raise GeoInspectionError("GEO expression table contains no feature rows")
    if not table_ended:
        warnings.append("The table end marker was not found before the file ended.")
    if sample_titles and len(sample_titles) != sample_count:
        warnings.append(
            (
                f"Metadata reports {len(sample_titles)} sample titles; "
                f"table has {sample_count} columns."
            )
        )
    if sample_accessions and len(sample_accessions) != sample_count:
        warnings.append(
            f"Metadata reports {len(sample_accessions)} sample accessions; "
            f"table has {sample_count} columns."
        )
    if organisms and len(set(organisms)) > 1:
        warnings.append("The GEO record reports more than one organism across samples.")
    if malformed_rows:
        warnings.append("Some feature rows are malformed or have inconsistent column counts.")
    if duplicate_feature_ids:
        warnings.append("Duplicate feature identifiers were detected.")

    integer_like = (
        numeric_cells > 0
        and non_numeric_cells == 0
        and negative_numeric_cells == 0
        and non_negative_integer_cells == numeric_cells
    )
    warnings.extend(
        [
            "This inspection is structural only; it does not validate the experiment design.",
            "Integer-like values do not prove raw sequencing counts. Check GEO processing metadata "
            "and source study methods before selecting DESeq2.",
            "GEO Series Matrix values are often processed or normalized; use raw count data "
            "when a count-based model requires it.",
        ]
    )
    return GeoSeriesMatrixInspection(
        accession=accession.upper(),
        title=title,
        sample_count=sample_count,
        sample_accessions=sample_accessions[:max_samples],
        organisms=sorted(set(organisms))[:50],
        platform_ids=platform_ids[:50],
        gene_rows=gene_rows,
        malformed_rows=malformed_rows,
        duplicate_feature_ids=duplicate_feature_ids,
        missing_numeric_cells=missing_numeric_cells,
        numeric_cells=numeric_cells,
        non_numeric_cells=non_numeric_cells,
        non_negative_integer_cells=non_negative_integer_cells,
        negative_numeric_cells=negative_numeric_cells,
        uncompressed_bytes_scanned=uncompressed_bytes,
        may_be_integer_like=integer_like,
        warnings=warnings,
    )
