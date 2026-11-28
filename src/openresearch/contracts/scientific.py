"""Contracts for scientific tool requests, results, approvals, and provenance."""

from datetime import datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field, JsonValue, field_validator, model_validator

from openresearch.contracts.base import (
    CONTRACT_SCHEMA_VERSION,
    StrictContract,
    TimestampedContract,
    utc_now,
)


class ArtifactAccess(StrEnum):
    """Access classification carried with stored artifact references."""

    PUBLIC = "public"
    INTERNAL = "internal"
    RESTRICTED = "restricted"
    SENSITIVE = "sensitive"


class ToolStatus(StrEnum):
    """Terminal status of one tool execution attempt."""

    SUCCEEDED = "succeeded"
    FAILED = "failed"
    DENIED = "denied"


class ApprovalState(StrEnum):
    """Decision state recorded by the trusted approval subsystem."""

    APPROVED = "approved"
    REJECTED = "rejected"


class ArtifactProvenance(StrictContract):
    """Small, typed provenance record associated with an artifact."""

    source_name: str | None = Field(default=None, max_length=500)
    source_uri: str | None = Field(default=None, max_length=2048)
    source_version: str | None = Field(default=None, max_length=200)
    license: str | None = Field(default=None, max_length=500)
    retrieved_at: datetime | None = None
    producer_tool_id: str | None = Field(default=None, max_length=200)
    producer_tool_version: str | None = Field(default=None, max_length=50)
    input_artifact_ids: list[str] = Field(default_factory=list)
    parameters_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")

    @field_validator("retrieved_at")
    @classmethod
    def validate_retrieved_at_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("retrieved_at must include timezone information")
        return value

    @model_validator(mode="after")
    def validate_producer_identity(self) -> "ArtifactProvenance":
        if bool(self.producer_tool_id) != bool(self.producer_tool_version):
            raise ValueError("producer_tool_id and producer_tool_version must be set together")
        return self


class ArtifactRef(TimestampedContract):
    """Reference to an artifact; large binary content is never embedded here."""

    schema_version: Literal["1.0"] = CONTRACT_SCHEMA_VERSION
    artifact_id: str = Field(min_length=1, max_length=200)
    uri: str = Field(min_length=1, max_length=2048)
    media_type: str | None = Field(default=None, max_length=255)
    size_bytes: int | None = Field(default=None, ge=0)
    sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    access: ArtifactAccess = ArtifactAccess.INTERNAL
    provenance: ArtifactProvenance | None = None

    @field_validator("uri")
    @classmethod
    def validate_uri_has_no_whitespace(cls, value: str) -> str:
        if any(character.isspace() for character in value):
            raise ValueError("artifact uri must not contain whitespace")
        return value


class ToolRequest(TimestampedContract):
    """Validated envelope for one requested scientific tool invocation."""

    schema_version: Literal["1.0"] = CONTRACT_SCHEMA_VERSION
    request_id: UUID = Field(default_factory=uuid4)
    project_id: str = Field(min_length=1, max_length=200)
    run_id: str = Field(min_length=1, max_length=200)
    correlation_id: UUID = Field(default_factory=uuid4)
    tool_id: str = Field(min_length=3, max_length=200, pattern=r"^[a-z][a-z0-9_.-]+$")
    tool_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    inputs: dict[str, JsonValue]
    input_artifacts: list[ArtifactRef] = Field(default_factory=list)
    requested_by: str | None = Field(default=None, min_length=1, max_length=200)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=200)
    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("created_at")
    @classmethod
    def validate_created_at_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("created_at must include timezone information")
        return value


class ToolError(StrictContract):
    """Machine-readable execution error safe to return to an API caller."""

    code: str = Field(pattern=r"^[A-Z][A-Z0-9_]{1,79}$")
    message: str = Field(min_length=1, max_length=1000)
    retryable: bool = False
    details: dict[str, JsonValue] = Field(default_factory=dict)


class ToolResult(StrictContract):
    """Structured result for a single tool execution attempt."""

    schema_version: Literal["1.0"] = CONTRACT_SCHEMA_VERSION
    request_id: UUID
    execution_id: UUID
    status: ToolStatus
    output: dict[str, JsonValue] = Field(default_factory=dict)
    output_artifacts: list[ArtifactRef] = Field(default_factory=list)
    errors: list[ToolError] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    output_schema_validated: bool = False
    started_at: datetime
    completed_at: datetime
    duration_ms: int = Field(ge=0)

    @field_validator("started_at", "completed_at")
    @classmethod
    def validate_timestamp_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("execution timestamps must include timezone information")
        return value

    @model_validator(mode="after")
    def validate_terminal_state(self) -> "ToolResult":
        if self.completed_at < self.started_at:
            raise ValueError("completed_at cannot precede started_at")
        if self.status == ToolStatus.SUCCEEDED:
            if self.errors:
                raise ValueError("a succeeded result cannot contain errors")
            if not self.output_schema_validated:
                raise ValueError("a succeeded result must have validated output")
        elif not self.errors:
            raise ValueError("failed or denied results must contain at least one error")
        return self


class ApprovalDecision(TimestampedContract):
    """Approval evidence supplied by a trusted application-side approval service.

    The request digest binds approval to the exact requested tool, version, inputs,
    project/run, and input artifact references. Do not accept these objects directly
    from an LLM or an untrusted client; authenticate the approver and persist decisions.
    """

    schema_version: Literal["1.0"] = CONTRACT_SCHEMA_VERSION
    approval_id: UUID = Field(default_factory=uuid4)
    request_id: UUID
    request_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    state: ApprovalState
    decided_by: str = Field(min_length=1, max_length=200)
    reason: str | None = Field(default=None, max_length=2000)
    expires_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("created_at", "expires_at")
    @classmethod
    def validate_timestamp_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("approval timestamps must include timezone information")
        return value

    @model_validator(mode="after")
    def validate_expiry(self) -> "ApprovalDecision":
        if self.expires_at is not None and self.expires_at <= self.created_at:
            raise ValueError("expires_at must be later than created_at")
        return self


class ExecutionRecord(StrictContract):
    """Audit metadata for one tool execution attempt; excludes large payloads."""

    schema_version: Literal["1.0"] = CONTRACT_SCHEMA_VERSION
    execution_id: UUID
    request_id: UUID
    project_id: str = Field(min_length=1, max_length=200)
    run_id: str = Field(min_length=1, max_length=200)
    tool_id: str = Field(min_length=3, max_length=200)
    tool_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    status: ToolStatus
    started_at: datetime
    completed_at: datetime
    duration_ms: int = Field(ge=0)
    request_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    input_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    input_artifact_ids: list[str] = Field(default_factory=list)
    approval_id: UUID | None = None
    output_artifact_ids: list[str] = Field(default_factory=list)
    error_codes: list[str] = Field(default_factory=list)

    @field_validator("started_at", "completed_at")
    @classmethod
    def validate_timestamp_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("execution timestamps must include timezone information")
        return value

    @model_validator(mode="after")
    def validate_execution_window(self) -> "ExecutionRecord":
        if self.completed_at < self.started_at:
            raise ValueError("completed_at cannot precede started_at")
        return self
