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


class GeoSeriesMatrixInspection(BaseModel):
    """Bounded structural inspection of a GEO Series Matrix file."""

    model_config = ConfigDict(extra="forbid")

    accession: str
    title: str | None = None
    sample_count: int = Field(ge=0)
    sample_accessions: list[str] = Field(default_factory=list)
    organisms: list[str] = Field(default_factory=list)
    platform_ids: list[str] = Field(default_factory=list)
    gene_rows: int = Field(ge=0)
    malformed_rows: int = Field(ge=0)
    duplicate_feature_ids: int = Field(ge=0)
    missing_numeric_cells: int = Field(ge=0)
    numeric_cells: int = Field(ge=0)
    non_numeric_cells: int = Field(ge=0)
    non_negative_integer_cells: int = Field(ge=0)
    negative_numeric_cells: int = Field(ge=0)
    uncompressed_bytes_scanned: int = Field(ge=0)
    may_be_integer_like: bool
    raw_count_status: str = (
        "Not determined by format inspection. Integer-like values may still be "
        "normalized or transformed. Verify GEO processing metadata and the original study."
    )
    warnings: list[str] = Field(default_factory=list)
