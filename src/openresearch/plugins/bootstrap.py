"""Core-owned bootstrap for trusted, statically allowlisted built-in plugins."""
from pathlib import Path

from fastapi import Depends, FastAPI

from openresearch.plugins.api import create_plugin_status_router
from openresearch.plugins.registry import PluginRegistry
from openresearch.plugins.security import require_authenticated_project_scope

# Explicit imports are the complete executable backend allowlist. Manifest values
# never cause imports or code execution.
from openresearch.plugins.builtin.molecular_docking.plugin import register as register_docking
from openresearch.plugins.builtin.literature_search.plugin import register as register_literature
from openresearch.plugins.builtin.protein_analysis.plugin import register as register_protein
from openresearch.plugins.builtin.report_generation.plugin import register as register_reports
from openresearch.plugins.builtin.transcriptomics.plugin import register as register_transcriptomics


BUILTIN_ENTRYPOINTS = {
    "openresearch.plugins.builtin.molecular_docking.plugin:register": register_docking,
    "openresearch.plugins.builtin.literature_search.plugin:register": register_literature,
    "openresearch.plugins.builtin.protein_analysis.plugin:register": register_protein,
    "openresearch.plugins.builtin.transcriptomics.plugin:register": register_transcriptomics,
    "openresearch.plugins.builtin.report_generation.plugin:register": register_reports,
}


def install_builtin_plugins(app: FastAPI) -> PluginRegistry:
    """Discover, validate and stage approved built-ins; mount behind fail-closed auth."""
    registry = PluginRegistry(
        core_version=app.version,
        route_dependencies=(Depends(require_authenticated_project_scope),),
    )
    builtin_directory = Path(__file__).resolve().parent / "builtin"
    registry.discover_directory(builtin_directory)
    registry.validate()
    registry.activate_all(BUILTIN_ENTRYPOINTS)

    # The status API is protected by the same core authorization boundary.
    app.include_router(
        create_plugin_status_router(
            registry,
            dependencies=(Depends(require_authenticated_project_scope),),
        )
    )
    for registration in registry.registrations():
        for router_registration in registration.routers:
            router_registration.mount(app)

    app.state.plugin_registry = registry

    async def startup_health_checks() -> None:
        await registry.run_startup_health_checks()

    app.add_event_handler("startup", startup_health_checks)
    return registry
