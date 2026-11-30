"""Thin GEO discovery adapter; analysis execution remains in the existing core API."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from openresearch.contracts.datasets import GeoSearchResponse
from openresearch.datasets.geo import GeoClient, GeoError
from openresearch.plugins.builtin.dependencies import get_geo_client

router = APIRouter(tags=["plugin:transcriptomics"])


@router.get("/geo/search", response_model=GeoSearchResponse)
async def search_geo(
    query: Annotated[str, Query(min_length=3, max_length=500)],
    client: Annotated[GeoClient, Depends(get_geo_client)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> GeoSearchResponse:
    """Return GEO Series metadata candidates, not a quality assessment."""
    try:
        return await client.search(query, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except GeoError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
