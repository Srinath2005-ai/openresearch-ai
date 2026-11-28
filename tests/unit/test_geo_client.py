"""Tests for GEO Series metadata search and file download."""

import asyncio
import hashlib

import httpx
import pytest

from openresearch.datasets.geo import GeoClient, GeoError


def run(coroutine):
    return asyncio.run(coroutine)


def test_geo_search_returns_gse_metadata_candidates() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/esearch.fcgi"):
            return httpx.Response(
                200,
                json={"esearchresult": {"count": "1", "idlist": ["999"]}},
            )
        return httpx.Response(
            200,
            json={
                "result": {
                    "999": {
                        "accession": "GSE12345",
                        "title": "Example human expression study",
                        "summary": "A summary of the study.",
                        "taxon": "Homo sapiens",
                        "n_samples": "8",
                        "pubdate": "2023",
                        "gpl": ["GPL123"],
                    }
                }
            },
        )

    client = GeoClient(
        transport=httpx.MockTransport(handler),
        minimum_request_interval=0.001,
    )
    result = run(client.search("OSMR schizophrenia", limit=5))

    assert result.total_results == 1
    assert result.results[0].accession == "GSE12345"
    assert result.results[0].sample_count == 8
    assert result.results[0].organism == "Homo sapiens"
    assert "GSE12nnn" in str(result.results[0].series_matrix_url)


def test_geo_download_is_bounded_and_checksummed(tmp_path) -> None:
    body = b"!series_matrix_table_begin\nID_REF\tGSM1\tGSM2\nGENE1\t1\t2\n"

    client = GeoClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, content=body)),
        max_download_bytes=1024,
    )
    result = run(client.download_series_matrix("GSE12345", destination_root=tmp_path))

    path = tmp_path / result.relative_path
    assert path.read_bytes() == body
    assert result.sha256 == hashlib.sha256(body).hexdigest()
    assert result.size_bytes == len(body)
    assert result.compressed is True


def test_geo_download_rejects_invalid_accession_and_oversize(tmp_path) -> None:
    client = GeoClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, content=b"x" * 100)
        ),
        max_download_bytes=10,
    )
    with pytest.raises(ValueError):
        run(client.download_series_matrix("../../etc/passwd", destination_root=tmp_path))
    with pytest.raises(GeoError, match="exceeds configured maximum"):
        run(client.download_series_matrix("GSE12345", destination_root=tmp_path))
