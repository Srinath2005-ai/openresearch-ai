"""Typed contracts shared across OpenResearch AI application layers."""

from openresearch.contracts.evidence import (
    EvidenceInput,
    EvidenceRecord,
    EvidenceReviewEvent,
    EvidenceReviewRequest,
    ResearchCaseInput,
    ResearchCaseRecord,
    SourceInput,
    SourceRecord,
)
from openresearch.contracts.research import (
    ResearchPlan,
    ResearchPlanStep,
    ResearchRequest,
)

__all__ = [
    "EvidenceInput",
    "EvidenceRecord",
    "EvidenceReviewEvent",
    "EvidenceReviewRequest",
    "ResearchCaseInput",
    "ResearchCaseRecord",
    "ResearchPlan",
    "ResearchPlanStep",
    "ResearchRequest",
    "SourceInput",
    "SourceRecord",
]
