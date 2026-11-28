"""Contracts for external literature-search results."""

from datetime import datetime

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field


class PubMedArticle(BaseModel):
    """Bibliographic metadata returned by PubMed ESummary."""

    model_config = ConfigDict(extra="forbid")

    pmid: str = Field(pattern=r"^\d{1,12}$")
    title: str = Field(min_length=1, max_length=1_000)
    authors: list[str] = Field(default_factory=list, max_length=100)
    publication_year: int | None = Field(default=None, ge=1600, le=2200)
    doi: str | None = Field(default=None, max_length=255)
    journal: str | None = Field(default=None, max_length=500)
    url: AnyHttpUrl


class PubMedSearchResponse(BaseModel):
    """A bounded PubMed metadata search result set."""

    model_config = ConfigDict(extra="forbid")

    query: str
    total_results: int = Field(ge=0)
    results: list[PubMedArticle] = Field(max_length=50)


class PubMedAbstract(BaseModel):
    """Abstract retrieved from PubMed EFetch, with explicit source attribution."""

    model_config = ConfigDict(extra="forbid")

    pmid: str = Field(pattern=r"^\\d{1,12}$")
    title: str
    abstract: str = Field(min_length=1, max_length=30_000)
    authors: list[str] = Field(default_factory=list)
    journal: str | None = None
    publication_year: int | None = None
    url: AnyHttpUrl
    retrieved_at: datetime
    access_note: str = (
        "PubMed abstract record only; this response does not imply full-text access "
        "or reuse rights."
    )
