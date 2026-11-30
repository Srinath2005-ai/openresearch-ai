"""Built-in UniProt/AlphaFold plugin router factory."""

from fastapi import APIRouter

from .config import ProteinAnalysisPluginConfig
from .routes import router

PLUGIN_ID = "openresearch.protein_analysis"
PLUGIN_CONFIG_SCHEMA = ProteinAnalysisPluginConfig
CAPABILITIES = (
    "protein.uniprot.search",
    "protein.uniprot.record",
    "protein.alphafold.prediction",
    "protein.alphafold.download",
)


def create_router() -> APIRouter:
    """Return protein metadata routes for core registration."""
    return router
