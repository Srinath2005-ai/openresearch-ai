"""Built-in transcriptomics plugin router factory."""

from fastapi import APIRouter

from .config import TranscriptomicsPluginConfig
from .routes import router

PLUGIN_ID = "openresearch.transcriptomics"
PLUGIN_CONFIG_SCHEMA = TranscriptomicsPluginConfig
CAPABILITIES = (
    "transcriptomics.geo.search",
    "transcriptomics.geo.download",
    "transcriptomics.differential_expression",
    "transcriptomics.pathway_enrichment",
)


def create_router() -> APIRouter:
    """Return GEO discovery routes; analysis remains on approval-gated core routes."""
    return router
