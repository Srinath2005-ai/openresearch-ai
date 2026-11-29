"""Built-in PubMed plugin router factory.

The core PluginRegistrar is not present on this branch yet. This deliberately exports
a router factory rather than guessing the registrar's Python signature. Workstream 01
must bind this factory through the agreed registrar before the manifest can be activated.
"""

from fastapi import APIRouter

from .config import LiteraturePluginConfig
from .routes import router

PLUGIN_ID = "openresearch.literature_search"
PLUGIN_CONFIG_SCHEMA = LiteraturePluginConfig
CAPABILITIES = ("literature.pubmed.search", "literature.pubmed.abstract")


def create_router() -> APIRouter:
    """Return the plugin's namespaced routes for core registration."""
    return router
