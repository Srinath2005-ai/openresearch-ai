"""Core-owned configuration for enabling trusted built-in plugins."""

from __future__ import annotations

import os
from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, field_validator

from openresearch.plugins.manifest import PLUGIN_ID_PATTERN, PluginManifest


class PluginEnablementConfig(BaseModel):
    """Environment-driven built-in allowlist and denylist.

    ``OPENRESEARCH_ENABLED_PLUGINS`` is an optional allowlist. When set, only listed
    plugins are enabled, except that ``OPENRESEARCH_DISABLED_PLUGINS`` always wins.
    When no allowlist is set, each manifest's ``enabled_by_default`` value applies.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    enabled_plugins: frozenset[str] | None = None
    disabled_plugins: frozenset[str] = frozenset()

    @field_validator("enabled_plugins", "disabled_plugins")
    @classmethod
    def validate_plugin_ids(cls, values: frozenset[str] | None) -> frozenset[str] | None:
        if values is None:
            return None
        invalid = [value for value in values if not PLUGIN_ID_PATTERN.fullmatch(value)]
        if invalid:
            raise ValueError(f"invalid plugin identifier(s): {', '.join(sorted(invalid))}")
        return values

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> PluginEnablementConfig:
        """Read the allowlist/denylist without reading secrets or arbitrary config files."""
        source = os.environ if environ is None else environ
        enabled_raw = source.get("OPENRESEARCH_ENABLED_PLUGINS", "").strip()
        disabled_raw = source.get("OPENRESEARCH_DISABLED_PLUGINS", "").strip()
        enabled = frozenset(item.strip() for item in enabled_raw.split(",") if item.strip())
        disabled = frozenset(item.strip() for item in disabled_raw.split(",") if item.strip())
        return cls(enabled_plugins=enabled or None, disabled_plugins=disabled)

    def is_enabled(self, manifest: PluginManifest) -> bool:
        if manifest.id in self.disabled_plugins:
            return False
        if self.enabled_plugins is not None:
            return manifest.id in self.enabled_plugins
        return manifest.enabled_by_default
