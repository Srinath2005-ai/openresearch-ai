"""Configuration contract for report generation."""

from pydantic import BaseModel, ConfigDict


class ReportGenerationPluginConfig(BaseModel):
    """No extra settings; report scope derives from the selected persisted run."""

    model_config = ConfigDict(extra="forbid")
