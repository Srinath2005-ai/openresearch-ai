"""Tests for bounded GEO Series Matrix inspection."""

import gzip

import pytest

from openresearch.datasets.inspect import GeoInspectionError, inspect_geo_series_matrix


def write_matrix(path, content: str) -> None:
    path.write_bytes(gzip.compress(content.encode("utf-8")))


def test_inspects_samples_features_and_mixed_expression_values(tmp_path) -> None:
    path = tmp_path / "GSE12345_series_matrix.txt.gz"
    write_matrix(
        path,
        """!Series_title "Example expression study"
!Sample_title "Control 1" "Case 1"
!Sample_geo_accession "GSM100" "GSM101"
!Sample_organism_ch1 "Homo sapiens" "Homo sapiens"
!Sample_platform_id "GPL570" "GPL570"
!series_matrix_table_begin
"ID_REF" "GSM100" "GSM101"
"GENE1" "12" "30"
"GENE2" "NA" "1.5"
!series_matrix_table_end
""",
    )

    report = inspect_geo_series_matrix(path, accession="GSE12345")

    assert report.title == "Example expression study"
    assert report.sample_count == 2
    assert report.sample_accessions == ["GSM100", "GSM101"]
    assert report.organisms == ["Homo sapiens"]
    assert report.platform_ids == ["GPL570"]
    assert report.gene_rows == 2
    assert report.missing_numeric_cells == 1
    assert report.numeric_cells == 3
    assert report.non_negative_integer_cells == 2
    assert report.may_be_integer_like is False
    assert "does not prove raw" in report.raw_count_status


def test_integer_like_matrix_is_not_declared_verified_raw_counts(tmp_path) -> None:
    path = tmp_path / "GSE12346_series_matrix.txt.gz"
    write_matrix(
        path,
        """!Series_title "Integer-valued example"
!Sample_title "Sample 1" "Sample 2"
!series_matrix_table_begin
"ID_REF" "GSM1" "GSM2"
"GENE1" "10" "20"
"GENE2" "1" "0"
!series_matrix_table_end
""",
    )

    report = inspect_geo_series_matrix(path, accession="GSE12346")

    assert report.may_be_integer_like is True
    assert "Not determined by format inspection" in report.raw_count_status
    assert any("do not prove raw sequencing counts" in warning for warning in report.warnings)


def test_rejects_file_without_expression_table(tmp_path) -> None:
    path = tmp_path / "not_a_matrix.gz"
    write_matrix(path, "!Series_title \"Only metadata\"\n")

    with pytest.raises(GeoInspectionError, match="table_begin"):
        inspect_geo_series_matrix(path, accession="GSE12345")


def test_enforces_uncompressed_size_limit(tmp_path) -> None:
    path = tmp_path / "large_matrix.gz"
    write_matrix(
        path,
        "!Series_title \"Example\"\n" + ("!Sample_title \"sample\"\n" * 100),
    )

    with pytest.raises(GeoInspectionError, match="uncompressed Series Matrix"):
        inspect_geo_series_matrix(
            path,
            accession="GSE12345",
            max_uncompressed_bytes=100,
        )
