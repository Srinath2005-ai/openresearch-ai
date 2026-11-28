"""Contracts for GEO dataset discovery and downloads."""

from datetime import datetime

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field


class GeoDataset(BaseModel):
    """GEO Series metadata candidate returned by NCBI Entrez."""

    model_config = ConfigDict(extra="forbid")

    accession: str = Field(pattern=r"^GSE\d+$")
    title: str = Field(min_length=1, max_length=1_000)
    summary: str | None = Field(default=None, max_length=10_000)
    organism: str | None = Field(default=None, max_length=300)
    sample_count: int | None = Field(default=None, ge=0)
    publication_date: str | None = None
    platform_ids: list[str] = Field(default_factory=list)
    record_url: AnyHttpUrl
    series_matrix_url: AnyHttpUrl


class GeoSearchResponse(BaseModel):
    """Bounded GEO search results with total match count."""

    model_config = ConfigDict(extra="forbid")

    query: str
    total_results: int = Field(ge=0)
    results: list[GeoDataset] = Field(max_length=50)


class DownloadedDataset(BaseModel):
    """Downloaded GEO file with checksum and metadata."""

    accession: str
    filename: str
    relative_path: str
    size_bytes: int = Field(ge=0)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_url: AnyHttpUrl
    retrieved_at: datetime
    compressed: bool = True
