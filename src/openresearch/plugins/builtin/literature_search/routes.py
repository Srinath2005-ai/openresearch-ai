"""Thin namespaced adapters over the existing PubMed client."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from openresearch.contracts.literature import PubMedAbstract, PubMedSearchResponse
from openresearch.literature.pubmed import PubMedClient, PubMedError
from openresearch.plugins.builtin.dependencies import get_pubmed_client

router = APIRouter(tags=["plugin:literature-search"])


@router.get("/search", response_model=PubMedSearchResponse)
async def search_pubmed(
    query: Annotated[str, Query(min_length=3, max_length=500)],
    client: Annotated[PubMedClient, Depends(get_pubmed_client)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> PubMedSearchResponse:
    """Return PubMed metadata candidates; no source is saved automatically."""
    try:
        return await client.search(query, max_results=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PubMedError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/{pmid}/abstract", response_model=PubMedAbstract)
async def fetch_pubmed_abstract(
    pmid: str, client: Annotated[PubMedClient, Depends(get_pubmed_client)]
) -> PubMedAbstract:
    """Return an abstract record; this endpoint does not retrieve full text."""
    try:
        return await client.fetch_abstract(pmid)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PubMedError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
