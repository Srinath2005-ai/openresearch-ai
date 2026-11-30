"""Core registrar adapter for the protein analysis built-in plugin."""

from openresearch.plugins.api import PluginRegistrar

from .routes import router

PLUGIN_ID = "openresearch.protein_analysis"

def register(registrar: PluginRegistrar) -> None:
    if registrar.manifest.id != PLUGIN_ID:
        raise ValueError("Plugin registrar manifest does not match this adapter.")
    registrar.register_router(router)
    registrar.register_capability("protein.uniprot.search")
    registrar.register_capability("protein.uniprot.record")
    registrar.register_capability("protein.alphafold.prediction")
    registrar.register_capability("protein.alphafold.download")
"""Core registrar adapter for the protein analysis built-in plugin."""

from openresearch.plugins.api import PluginRegistrar

from .routes import router

PLUGIN_ID = "openresearch.protein_analysis"

def register(registrar: PluginRegistrar) -> None:
    if registrar.manifest.id != PLUGIN_ID:
        raise ValueError("Plugin registrar manifest does not match this adapter.")
    registrar.register_router(router)
    registrar.register_capability("protein.uniprot.search")
    registrar.register_capability("protein.uniprot.record")
    registrar.register_capability("protein.alphafold.prediction")
    registrar.register_capability("protein.alphafold.download")
