"""Trusted built-in plugin framework for OpenResearch AI."""

from openresearch.plugins.api import (
    PluginRegistrar,
    PluginRegistration,
    PluginStatus,
    create_plugin_status_router,
)
from openresearch.plugins.config import PluginEnablementConfig
from openresearch.plugins.context import PluginContext
from openresearch.plugins.manifest import PluginManifest, load_manifest
from openresearch.plugins.registry import PluginRegistry, PluginState

__all__ = [
    "PluginContext",
    "PluginEnablementConfig",
    "PluginManifest",
    "PluginRegistrar",
    "PluginRegistration",
    "PluginRegistry",
    "PluginState",
    "PluginStatus",
    "create_plugin_status_router",
    "load_manifest",
]
