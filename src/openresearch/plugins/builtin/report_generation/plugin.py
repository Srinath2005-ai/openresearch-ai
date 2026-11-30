"""Core registrar adapter for the report generation built-in plugin."""

from openresearch.plugins.api import PluginRegistrar

from .routes import router

PLUGIN_ID = "openresearch.report_generation"

def register(registrar: PluginRegistrar) -> None:
    if registrar.manifest.id != PLUGIN_ID:
        raise ValueError("Plugin registrar manifest does not match this adapter.")
    registrar.register_router(router)
    registrar.register_capability("report.generate")
    registrar.register_capability("report.artifacts.read")
"""Core registrar adapter for the report generation built-in plugin."""

from openresearch.plugins.api import PluginRegistrar

from .routes import router

PLUGIN_ID = "openresearch.report_generation"

def register(registrar: PluginRegistrar) -> None:
    if registrar.manifest.id != PLUGIN_ID:
        raise ValueError("Plugin registrar manifest does not match this adapter.")
    registrar.register_router(router)
    registrar.register_capability("report.generate")
    registrar.register_capability("report.artifacts.read")
