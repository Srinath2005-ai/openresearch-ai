"""Shared model governance contracts."""

from enum import StrEnum


class ModelDataPolicy(StrEnum):
    """Maximum remote model egress permitted for a research case."""

    LOCAL_ONLY = "local_only"
    HYBRID_APPROVED = "hybrid_approved"
    CLOUD_ALLOWED = "cloud_allowed"
