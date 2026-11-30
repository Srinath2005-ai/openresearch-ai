"""Core registrar adapter for the literature search built-in plugin."""

from openresearch.plugins.api import PluginRegistrar

from .routes import router

PLUGIN_ID = "openresearch.literature-search"

def register(registrar: PluginRegistrar) -> None:
    if registrar.manifest.id != PLUGIN_ID:
        raise ValueError("Plugin registrar manifest does not match this adapter.")
    registrar.register_router(router)
    registrar.register_capability("literature.pubmed.search")
    registrar.register_capability("literature.pubmed.abstract")
"""Core registrar adapter for the literature search built-in plugin."""

from openresearch.plugins.api import PluginRegistrar

from .routes import router

PLUGIN_ID = "openresearch.literature-search"

def register(registrar: PluginRegistrar) -> None:
    if registrar.manifest.id != PLUGIN_ID:
        raise ValueError("Plugin registrar manifest does not match this adapter.")
    registrar.register_router(router)
    registrar.register_capability("literature.pubmed.search")
    registrar.register_capability("literature.pubmed.abstract")
