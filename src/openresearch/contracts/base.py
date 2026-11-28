"""Base types and shared validation for versioned API contracts."""

from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, field_validator

CONTRACT_SCHEMA_VERSION = "1.0"


class StrictContract(BaseModel):
    """Base model for cross-subsystem contracts.

    Unknown fields and implicit type coercion are rejected at trust boundaries.
    """

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        validate_assignment=True,
        str_strip_whitespace=True,
    )


def utc_now() -> datetime:
    """Return an aware UTC timestamp."""
    return datetime.now(timezone.utc)


class TimestampedContract(StrictContract):
    """Strict contract that requires an aware creation timestamp."""

    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def validate_created_at_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("created_at must include timezone information")
        return value
