"""Opt-in live smoke tests against public scientific providers.

These tests make real external requests and are excluded unless explicitly enabled.
"""

import asyncio
import os

import pytest

pytestmark = pytest.mark.skipif(
    os.getenv("OPENRESEARCH_RUN_LIVE_SCIENCE_TESTS") != "1",
    reason="Set OPENRESEARCH_RUN_LIVE_SCIENCE_TESTS=1 to run live provider smoke tests.",
)


def test_live_pubmed_search_and_abstract() -> None:
    from openresearch.literature.pubmed import PubMedClient

    async def execute():
        client = PubMedClient(minimum_request_interval=0.4)
        result = await client.search("cancer", max_results=1)
        assert result.total_results > 0
        assert result.results
        abstract = await client.fetch_abstract(result.results[0].pmid)
        assert abstract.pmid == result.results[0].pmid
        assert abstract.title

    asyncio.run(execute())


def test_live_geo_series_discovery() -> None:
    from openresearch.datasets.geo import GeoClient

    async def execute():
        client = GeoClient(minimum_request_interval=0.4, timeout_seconds=45)
        result = await client.search("breast cancer", limit=1)
        assert result.total_results > 0
        assert result.results
        assert result.results[0].accession.startswith("GSE")

    asyncio.run(execute())


def test_live_uniprot_alphafold_lookup_and_structure_download(tmp_path) -> None:
    from openresearch.structure.protein import ProteinStructureClient

    async def execute():
        client = ProteinStructureClient(timeout_seconds=45)
        protein = await client.get_uniprot("P04637")
        assert protein.accession == "P04637"
        assert protein.sequence_length > 0
        prediction = await client.get_alphafold_prediction("P04637")
        assert prediction.model_id
        downloaded = await client.download_prediction(
            prediction,
            format="cif",
            destination_root=tmp_path,
        )
        assert downloaded.sha256
        assert downloaded.size_bytes > 0
        assert (tmp_path / downloaded.relative_path).is_file()

    asyncio.run(execute())


def test_live_enrichr_executes_only_with_explicit_test_approval(tmp_path) -> None:
    from openresearch.omics.pathways import run_enrichr

    result = run_enrichr(
        ["TP53", "EGFR", "MYC", "BRCA1", "BRCA2", "CDK2", "MDM2"],
        gene_set_library="GO_Biological_Process_2023",
        output_dir=tmp_path,
        external_service_approved=True,
        cutoff=0.05,
    )

    assert result["method"] == "GSEApy Enrichr over-representation analysis"
    assert result["input_gene_count"] == 7
    assert (tmp_path / "pathway_enrichment.csv").is_file()
