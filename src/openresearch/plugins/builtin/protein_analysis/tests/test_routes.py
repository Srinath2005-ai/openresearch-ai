from fastapi import FastAPI
from fastapi.testclient import TestClient

from openresearch.contracts.structure import ProteinRecord, StructurePrediction
from openresearch.plugins.builtin.protein_analysis.routes import router


class FakeProteinClient:
    async def search_uniprot(self, gene_symbol: str, *, organism_id: int = 9606, limit: int = 10):
        return [
            ProteinRecord(
                accession="P12345",
                protein_name="Example receptor",
                gene_symbol=gene_symbol,
                organism="Homo sapiens",
                sequence_length=4,
                sequence="MABC",
                uniprot_url="https://www.uniprot.org/uniprotkb/P12345",
            )
        ]

    async def get_alphafold_prediction(self, accession: str) -> StructurePrediction:
        return StructurePrediction(
            accession=accession,
            model_id=f"AF-{accession}-F1",
            model_version=4,
            pdb_url="https://example.org/predicted.pdb",
            mmcif_url="https://example.org/predicted.cif",
        )


def test_uniprot_search_returns_sequence_record_and_source_id() -> None:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/plugins/openresearch.protein_analysis")
    app.state.protein_client = FakeProteinClient()

    response = TestClient(app).get(
        "/api/v1/plugins/openresearch.protein_analysis/uniprot/search",
        params={"gene_symbol": "OSMR"},
    )

    assert response.status_code == 200
    assert response.json()[0]["accession"] == "P12345"
    assert response.json()[0]["sequence"] == "MABC"


def test_alphafold_route_labels_prediction_as_predicted() -> None:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/plugins/openresearch.protein_analysis")
    app.state.protein_client = FakeProteinClient()

    response = TestClient(app).get(
        "/api/v1/plugins/openresearch.protein_analysis/uniprot/P12345/alphafold"
    )

    assert response.status_code == 200
    assert "Predicted structure" in response.json()["confidence_summary"]
