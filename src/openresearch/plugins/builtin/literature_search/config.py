"""Configuration contract for the PubMed plugin."""

from pydantic import BaseModel, ConfigDict


class LiteraturePluginConfig(BaseModel):
    """No plugin-specific settings are required; NCBI settings stay with PubMedClient."""

    model_config = ConfigDict(extra="forbid")
