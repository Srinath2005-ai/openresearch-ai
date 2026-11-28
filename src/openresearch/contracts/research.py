"""Strict request and response contracts for research planning."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ResearchRequest(BaseModel):
    """A research question submitted by a user."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(min_length=12, max_length=12_000)
    discipline: str | None = Field(default=None, max_length=200)
    context: str | None = Field(default=None, max_length=12_000)
    constraints: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("question", mode="before")
    @classmethod
    def trim_question(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("constraints")
    @classmethod
    def validate_constraints(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values]
        if any(not value for value in cleaned):
            raise ValueError("constraints must not contain blank entries")
        if any(len(value) > 1_000 for value in cleaned):
            raise ValueError("each constraint must be at most 1000 characters")
        return cleaned


ExecutionOperation = Literal[
    "geo_series_matrix_download",
    "differential_expression",
    "pathway_enrichment",
    "alphafold_structure_download",
    "vina_docking",
]


class ResearchPlanStep(BaseModel):
    """One proposed step in a research plan."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=3, max_length=200)
    objective: str = Field(min_length=5, max_length=2_000)
    method: str = Field(min_length=5, max_length=4_000)
    inputs_needed: list[str] = Field(default_factory=list, max_length=20)
    expected_outputs: list[str] = Field(default_factory=list, max_length=20)
    approval_required: bool = True
    approval_reason: str | None = Field(default=None, max_length=1_000)
    execution_operation: ExecutionOperation | None = None

    @model_validator(mode="after")
    def require_approval_for_executable_operations(self) -> "ResearchPlanStep":
        if self.execution_operation is not None:
            if not self.approval_required:
                raise ValueError("Executable research operations must require approval")
            if not self.approval_reason:
                raise ValueError("Executable research operations require an approval reason")
        return self


class ResearchPlan(BaseModel):
    """A structured, proposed plan. It is not an execution record."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    summary: str = Field(min_length=10, max_length=4_000)
    steps: list[ResearchPlanStep] = Field(min_length=1, max_length=10)
    assumptions: list[str] = Field(default_factory=list, max_length=20)
    risks: list[str] = Field(default_factory=list, max_length=20)
    limitations: list[str] = Field(default_factory=list, max_length=20)
    questions_for_researcher: list[str] = Field(default_factory=list, max_length=15)
