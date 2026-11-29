"""Strict contracts for research cases, sources, and claim-level evidence."""

from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator, model_validator

from openresearch.contracts.model import ModelDataPolicy
from openresearch.contracts.research import ResearchRequest

SourceType = Literal[
    "journal_article",
    "preprint",
    "dataset",
    "protocol",
    "software",
    "other",
]
AccessLevel = Literal["not_accessed", "metadata_only", "abstract", "full_text"]
ClaimType = Literal[
    "observation",
    "association",
    "mechanistic_hypothesis",
    "causal_claim",
    "negative_result",
    "methodological",
]
EvidenceDirection = Literal["supports", "contradicts", "contextualizes", "unclear"]
AssessmentLevel = Literal["not_assessed", "low", "moderate", "high"]
CurationMethod = Literal["human_entered", "ai_assisted"]
ReviewStatus = Literal["unreviewed", "accepted", "rejected", "needs_revision"]


class ResearchCaseInput(ResearchRequest):
    """A research question saved as a persistent case."""


class ResearchCaseRecord(ResearchCaseInput):
    """Persisted research case with a stable identifier and model-data policy."""

    research_id: UUID = Field(default_factory=uuid4)
    created_at: datetime
    model_data_policy: ModelDataPolicy = ModelDataPolicy.LOCAL_ONLY
    approved_cloud_providers: list[str] = Field(default_factory=list)


class SourceInput(BaseModel):
    """Bibliographic/source metadata; this does not assert that content was read."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source_type: SourceType
    title: str = Field(min_length=5, max_length=1_000)
    authors: list[str] = Field(default_factory=list, max_length=100)
    publication_year: int | None = Field(default=None, ge=1600, le=2200)
    doi: str | None = Field(default=None, max_length=255)
    pmid: str | None = Field(default=None, pattern=r"^\d{1,12}$")
    url: AnyHttpUrl | None = None
    journal_or_repository: str | None = Field(default=None, max_length=500)
    access_level: AccessLevel = "not_accessed"
    license_or_terms: str | None = Field(
        default=None,
        max_length=2_000,
        description="Record known license or access terms; do not infer open access.",
    )
    accessed_at: datetime | None = None

    @field_validator("doi")
    @classmethod
    def normalize_doi(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        for prefix in ("https://doi.org/", "http://doi.org/", "http://dx.doi.org/"):
            if normalized.lower().startswith(prefix):
                normalized = normalized[len(prefix) :]
                break
        if not normalized:
            return None
        if not normalized.startswith("10.") or "/" not in normalized:
            raise ValueError("doi must look like a DOI (for example, 10.1000/example)")
        return normalized.lower()

    @field_validator("authors")
    @classmethod
    def validate_authors(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values]
        if any(not value for value in cleaned):
            raise ValueError("authors must not contain blank entries")
        if any(len(value) > 300 for value in cleaned):
            raise ValueError("each author entry must be at most 300 characters")
        return cleaned

    @model_validator(mode="after")
    def require_stable_identifier(self) -> "SourceInput":
        if not any((self.doi, self.pmid, self.url)):
            raise ValueError("provide at least one stable source identifier: DOI, PMID, or URL")
        return self


class SourceRecord(SourceInput):
    """Persisted source metadata with a stable internal identifier."""

    source_id: UUID = Field(default_factory=uuid4)
    created_at: datetime


class EvidenceInput(BaseModel):
    """A paraphrased, source-located claim and its provisional appraisal."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    research_id: UUID
    source_id: UUID
    claim_text: str = Field(
        min_length=10,
        max_length=3_000,
        description="Paraphrase the claim; do not paste extended copyrighted source text.",
    )
    claim_type: ClaimType
    direction: EvidenceDirection
    assessment_level: AssessmentLevel = "not_assessed"
    assessment_basis: str | None = Field(default=None, max_length=2_000)
    study_design: str = Field(min_length=2, max_length=200)
    organism_or_population: str | None = Field(default=None, max_length=500)
    method_summary: str | None = Field(default=None, max_length=3_000)
    limitations: list[str] = Field(default_factory=list, max_length=30)
    source_locator: str = Field(
        min_length=2,
        max_length=500,
        description="Section, figure, table, page, abstract, or other source location.",
    )
    curation_method: CurationMethod = "human_entered"

    @field_validator("limitations")
    @classmethod
    def validate_limitations(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values]
        if any(not value for value in cleaned):
            raise ValueError("limitations must not contain blank entries")
        if any(len(value) > 1_000 for value in cleaned):
            raise ValueError("each limitation must be at most 1000 characters")
        return cleaned

    @model_validator(mode="after")
    def require_basis_for_assessment(self) -> "EvidenceInput":
        if self.assessment_level != "not_assessed" and not self.assessment_basis:
            raise ValueError("assessment_basis is required when assessment_level is assigned")
        return self


class EvidenceRecord(EvidenceInput):
    """Persisted evidence record; new records always start unreviewed."""

    evidence_id: UUID = Field(default_factory=uuid4)
    review_status: ReviewStatus = "unreviewed"
    last_reviewed_at: datetime | None = None
    created_at: datetime


class EvidenceReviewRequest(BaseModel):
    """Append a review decision to an evidence record."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    status: Literal["accepted", "rejected", "needs_revision"]
    note: str | None = Field(default=None, max_length=2_000)


class EvidenceClassificationAmendmentRequest(BaseModel):
    """Correct claim classification before formal evidence review."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    claim_type: ClaimType
    note: str = Field(min_length=3, max_length=2_000)


class EvidenceClassificationAmendmentEvent(BaseModel):
    """Immutable history entry for a correction to claim classification."""

    amendment_id: UUID
    evidence_id: UUID
    previous_claim_type: ClaimType
    new_claim_type: ClaimType
    note: str
    created_at: datetime


class EvidenceReviewEvent(BaseModel):
    """Immutable history entry for a change in evidence review status."""

    review_event_id: UUID
    evidence_id: UUID
    previous_status: ReviewStatus
    new_status: Literal["accepted", "rejected", "needs_revision"]
    note: str | None
    created_at: datetime
