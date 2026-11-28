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
        '!Series_title "Example"\\n' + ('!Sample_title "sample"\\n' * 100),
    )

    with pytest.raises(GeoInspectionError, match="(?i)uncompressed Series Matrix"):
        inspect_geo_series_matrix(
            path,
            accession="GSE12345",
            max_uncompressed_bytes=100,
        )
