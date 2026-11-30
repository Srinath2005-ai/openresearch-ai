"""API integration tests for UniProt and AlphaFold plugin adapters."""

import asyncio

import httpx

from openresearch.api.app import create_app
from openresearch.contracts.identity import VerifiedExternalIdentity
from openresearch.structure.protein import ProteinStructureClient


def attach_test_identity(app) -> None:
    if getattr(app.state, "_test_identity_middleware", False):
        return
    user, _workspace = app.state.identity_store.provision_verified_identity(
        VerifiedExternalIdentity(
            issuer="https://test-idp.local/realms/openresearch",
            subject="protein-plugin-test-user",
            display_name="Protein Plugin Test User",
        )
    )
    principal = app.state.identity_store.load_principal(user.user_id)

    @app.middleware("http")
    async def attach_principal(request, call_next):
        request.state.authenticated_principal = principal
        return await call_next(request)


    app.state._test_identity_middleware = True


def request_api(app, method: str, path: str):
    attach_test_identity(app)

    async def send_request():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://openresearch.test",
        ) as client:
            return await client.request(method, path)

    return asyncio.run(send_request())


def test_protein_plugin_resolves_uniprot_and_alphafold_metadata(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("OPENRESEARCH_ENABLED_PLUGINS", "openresearch.protein-analysis")

    def protein_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/uniprotkb/search"):
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "primaryAccession": "P12345",
                            "proteinDescription": {
                                "recommendedName": {"fullName": {"value": "Example receptor"}}
                            },
                            "genes": [{"geneName": {"value": "OSMR"}}],
                            "organism": {"scientificName": "Homo sapiens"},
                            "sequence": {"value": "MPEPTIDE"},
                        }
                    ]
                },
            )
        if request.url.path.endswith("/api/prediction/P12345"):
            return httpx.Response(
                200,
                json=[
                    {
                        "entryId": "AF-P12345-F1",
                        "latestVersion": 6,
                        "pdbUrl": "https://alphafold.ebi.ac.uk/files/AF-P12345-F1-model_v6.pdb",
                        "cifUrl": "https://alphafold.ebi.ac.uk/files/AF-P12345-F1-model_v6.cif",
                    }
                ],
            )
        return httpx.Response(404)

    protein_client = ProteinStructureClient(transport=httpx.MockTransport(protein_handler))
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "protein-plugin.sqlite3",
        protein_client=protein_client,
    )

    search = request_api(
        app,
        "GET",
        "/api/v1/plugins/openresearch.protein-analysis/uniprot/search?gene_symbol=OSMR",
    )
    assert search.status_code == 200
    assert search.json()[0]["accession"] == "P12345"
    assert search.json()[0]["sequence_length"] == 8

    prediction = request_api(
        app,
        "GET",
        "/api/v1/plugins/openresearch.protein-analysis/uniprot/P12345/alphafold",
    )
    assert prediction.status_code == 200
    assert prediction.json()["model_id"] == "AF-P12345-F1"
    assert prediction.json()["model_version"] == 6
