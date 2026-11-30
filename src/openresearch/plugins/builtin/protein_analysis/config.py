"""Configuration contract for UniProt and AlphaFold adapters."""

from pydantic import BaseModel, ConfigDict


class ProteinAnalysisPluginConfig(BaseModel):
    """No extra settings; provider timeouts and limits remain in ProteinStructureClient."""

    model_config = ConfigDict(extra="forbid")
