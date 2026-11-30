"""Backend registrar adapter for the molecular docking capability."""

from openresearch.plugins.api import PluginRegistrar

from .routes import router

PLUGIN_ID = "openresearch.molecular-docking"


def register(registrar: PluginRegistrar) -> None:
    if registrar.manifest.id != PLUGIN_ID:
        raise ValueError("Plugin registrar manifest does not match this adapter.")
    registrar.register_router(router)
    registrar.register_capability("molecular_docking.vina.execute")
