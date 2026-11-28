"""Contracts for persistent research runs, approvals, artifacts, and conversations."""

from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from openresearch.contracts.research import ExecutionOperation, ResearchPlan, ResearchRequest

RunStatus = Literal[
    "draft", "awaiting_approval", "approved", "running", "completed", "failed", "cancelled"
]
StepStatus = Literal[
    "pending", "awaiting_approval", "approved", "running", "completed", "failed", "skipped"
]
ApprovalStatus = Literal["not_required", "pending", "approved", "rejected"]
ArtifactKind = Literal[
    "literature_search",
    "dataset",
    "expression_matrix",
    "differential_expression",
    "pathway_enrichment",
    "protein_sequence",
    "protein_structure",
    "docking_result",
    "figure",
    "report",
    "other",
]
MessageRole = Literal["user", "assistant"]


class ResearchRunInput(BaseModel):
    """Create a persistent research run from an existing case and proposed plan."""

    model_config = ConfigDict(extra="forbid")

    research_id: UUID
    title: str = Field(min_length=3, max_length=300)
    request: ResearchRequest
    plan: ResearchPlan


class ResearchStepRecord(BaseModel):
    """One immutable-in-identity workflow step with mutable execution state."""

    step_id: UUID = Field(default_factory=uuid4)
    run_id: UUID
    ordinal: int = Field(ge=1)
    key: str = Field(min_length=2, max_length=80)
    title: str = Field(min_length=3, max_length=200)
    objective: str = Field(min_length=5, max_length=2_000)
    method: str = Field(min_length=5, max_length=4_000)
    status: StepStatus = "pending"
    approval_status: ApprovalStatus = "not_required"
    approval_reason: str | None = Field(default=None, max_length=1_000)
    execution_operation: ExecutionOperation | None = None
    input_manifest: dict = Field(default_factory=dict)
    output_manifest: dict = Field(default_factory=dict)
    error_message: str | None = Field(default=None, max_length=4_000)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime


class ResearchRunRecord(BaseModel):
    """Persistent research run and its complete plan snapshot."""

    run_id: UUID = Field(default_factory=uuid4)
    research_id: UUID
    title: str
    request: ResearchRequest
    plan: ResearchPlan
    status: RunStatus = "draft"
    steps: list[ResearchStepRecord] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class RunEventRecord(BaseModel):
    """Append-only event in the run lifecycle."""

    event_id: UUID = Field(default_factory=uuid4)
    run_id: UUID
    step_id: UUID | None = None
    event_type: str = Field(min_length=2, max_length=100)
    actor: str = Field(default="owner", max_length=200)
    detail: dict = Field(default_factory=dict)
    created_at: datetime


class ApprovalRequest(BaseModel):
    """Explicit owner decision for one gated step."""

    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    rationale: str = Field(min_length=5, max_length=2_000)


class ArtifactRecord(BaseModel):
    """Artifact reference with checksum and reproducibility metadata."""

    artifact_id: UUID = Field(default_factory=uuid4)
    run_id: UUID
    step_id: UUID | None = None
    kind: ArtifactKind
    name: str = Field(min_length=1, max_length=300)
    relative_path: str = Field(min_length=1, max_length=1_000)
    media_type: str = Field(default="application/octet-stream", max_length=200)
    size_bytes: int = Field(ge=0)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    provenance: dict = Field(default_factory=dict)
    created_at: datetime


class ConversationCreate(BaseModel):
    """Create a persistent conversation, optionally attached to a research case."""

    model_config = ConfigDict(extra="forbid")

    research_id: UUID | None = None
    title: str = Field(default="Research conversation", min_length=3, max_length=200)


class ConversationRecord(BaseModel):
    """Persistent conversation header."""

    conversation_id: UUID = Field(default_factory=uuid4)
    research_id: UUID | None = None
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationMessageInput(BaseModel):
    """User message submitted through text or voice transcription."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    content: str = Field(min_length=1, max_length=12_000)
    modality: Literal["text", "voice_transcription"] = "text"


class ConversationMessageRecord(BaseModel):
    """Persisted user/assistant conversation turn."""

    message_id: UUID = Field(default_factory=uuid4)
    conversation_id: UUID
    role: MessageRole
    content: str = Field(min_length=1, max_length=20_000)
    modality: Literal["text", "voice_transcription"] = "text"
    created_at: datetime


class SpeechRequest(BaseModel):
    """Text to speak through a configured text-to-speech endpoint."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=8_000)
