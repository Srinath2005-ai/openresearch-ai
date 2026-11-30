"""Core registrar adapter for the transcriptomics built-in plugin."""

from openresearch.plugins.api import PluginRegistrar

from .routes import router

PLUGIN_ID = "openresearch.transcriptomics"

def register(registrar: PluginRegistrar) -> None:
    if registrar.manifest.id != PLUGIN_ID:
        raise ValueError("Plugin registrar manifest does not match this adapter.")
    registrar.register_router(router)
    registrar.register_capability("transcriptomics.geo.search")
    registrar.register_capability("transcriptomics.geo.download")
    registrar.register_capability("transcriptomics.differential_expression")
    registrar.register_capability("transcriptomics.pathway_enrichment")
"""Core registrar adapter for the transcriptomics built-in plugin."""

from openresearch.plugins.api import PluginRegistrar

from .routes import router

PLUGIN_ID = "openresearch.transcriptomics"

def register(registrar: PluginRegistrar) -> None:
    if registrar.manifest.id != PLUGIN_ID:
        raise ValueError("Plugin registrar manifest does not match this adapter.")
    registrar.register_router(router)
    registrar.register_capability("transcriptomics.geo.search")
    registrar.register_capability("transcriptomics.geo.download")
    registrar.register_capability("transcriptomics.differential_expression")
    registrar.register_capability("transcriptomics.pathway_enrichment")
