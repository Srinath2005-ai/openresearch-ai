"""Configuration schema for the existing AutoDock Vina runtime."""

from pydantic import BaseModel, ConfigDict


class DockingPluginConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    enabled: bool = True
