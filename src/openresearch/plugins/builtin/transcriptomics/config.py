"""Configuration contract for transcriptomics workflows."""

from pydantic import BaseModel, ConfigDict


class TranscriptomicsPluginConfig(BaseModel):
    """No additional settings; execution bounds and policy are enforced by existing services."""

    model_config = ConfigDict(extra="forbid")
