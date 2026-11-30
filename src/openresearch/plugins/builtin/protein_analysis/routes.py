"""Thin UniProt/AlphaFold adapters over the existing protein structure client."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from openresearch.plugins.builtin.dependencies import get_protein_client
from openresearch.structure.protein import ProteinStructureClient

from openresearch.contracts.structure import ProteinRecord, StructurePrediction
from openresearch.structure.protein import ProteinStructureError

router = APIRouter(tags=["plugin:protein-analysis"])


@router.get("/uniprot/search", response_model=list[ProteinRecord])
async def search_uniprot(
    request: Request,
    gene_symbol: Annotated[str, Query(min_length=1, max_length=30)],
    organism_id: Annotated[int, Query(gt=0)] = 9606,
    limit: Annotated[int, Query(ge=1, le=25)] = 10,
    client: ProteinStructureClient = Depends(get_protein_client),
) -> list[ProteinRecord]:
    """Resolve a gene symbol to candidate protein records; user review is required."""
    try:
        return await client.search_uniprot(gene_symbol, organism_id=organism_id, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ProteinStructureError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/uniprot/{accession}", response_model=ProteinRecord)
async def get_uniprot_record(
    accession: str, client: ProteinStructureClient = Depends(get_protein_client)
) -> ProteinRecord:
    """Retrieve a UniProt sequence record, not an experimental structure."""
    try:
        return await client.get_uniprot(accession)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ProteinStructureError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get(
    "/uniprot/{accession}/alphafold",
    response_model=StructurePrediction,
)
async def get_alphafold_prediction(
    accession: str,
    client: ProteinStructureClient = Depends(get_protein_client),
) -> StructurePrediction:
    """Retrieve predicted-model metadata; this is not experimental validation."""
    try:
        return await client.get_alphafold_prediction(accession)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ProteinStructureError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
