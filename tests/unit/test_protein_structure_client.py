"""Tests for UniProt sequence lookup and AlphaFold structure discovery."""

import asyncio

import httpx
import pytest

from openresearch.structure.protein import (
    ProteinStructureClient,
    ProteinStructureError,
)


def run(coroutine):
    return asyncio.run(coroutine)


def test_uniprot_search_parses_gene_sequence_and_taxon() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "primaryAccession": "Q12345",
                        "proteinDescription": {
                            "recommendedName": {"fullName": {"value": "Example receptor"}}
                        },
                        "genes": [{"geneName": {"value": "OSMR"}}],
                        "organism": {"scientificName": "Homo sapiens"},
                        "sequence": {"value": "MKTAA"},
                    }
                ]
            },
        )

    client = ProteinStructureClient(transport=httpx.MockTransport(handler))
    results = run(client.search_uniprot("OSMR"))

    assert len(results) == 1
    assert results[0].accession == "Q12345"
    assert results[0].gene_symbol == "OSMR"
    assert results[0].sequence_length == 5


def test_alphafold_prediction_metadata_does_not_claim_experimental_structure() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/api/prediction/Q12345")
        return httpx.Response(
            200,
            json=[
                {
                    "entryId": "AF-Q12345-F1",
                    "latestVersion": 4,
                    "pdbUrl": "https://files.example.test/model.pdb",
                    "cifUrl": "https://files.example.test/model.cif",
                    "paeDocUrl": "https://files.example.test/model_pae.json",
                }
            ],
        )

    client = ProteinStructureClient(transport=httpx.MockTransport(handler))
    result = run(client.get_alphafold_prediction("Q12345"))

    assert result.model_id == "AF-Q12345-F1"
    assert result.model_version == 4
    assert "not an experimentally determined structure" in result.confidence_summary


def test_alphafold_download_saves_checksum_and_rejects_missing_format(tmp_path) -> None:
    from openresearch.contracts.structure import StructurePrediction

    client = ProteinStructureClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, content=b"data_test\n")
        )
    )
    prediction = StructurePrediction(
        accession="Q12345",
        model_id="AF-Q12345-F1",
        mmcif_url="https://files.example.test/model.cif",
    )
    result = run(
        client.download_prediction(
            prediction,
            format="cif",
            destination_root=tmp_path,
        )
    )
    assert (tmp_path / result.relative_path).read_bytes() == b"data_test\n"
    with pytest.raises(ProteinStructureError, match="did not provide"):
        run(
            client.download_prediction(
                prediction.model_copy(update={"cif_url": None}),
                format="cif",
                destination_root=tmp_path,
            )
        )
