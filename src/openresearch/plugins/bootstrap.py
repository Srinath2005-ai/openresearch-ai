"""Core-owned bootstrap for trusted, statically allowlisted built-in plugins."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI

from openresearch.plugins.api import create_plugin_status_router
from openresearch.plugins.builtin.literature_search.plugin import register as register_literature
from openresearch.plugins.builtin.molecular_docking.plugin import register as register_docking
from openresearch.plugins.builtin.protein_analysis.plugin import register as register_protein
from openresearch.plugins.builtin.report_generation.plugin import register as register_reports
from openresearch.plugins.builtin.transcriptomics.plugin import register as register_transcriptomics
from openresearch.plugins.registry import PluginRegistry
from openresearch.plugins.security import require_active_workspace, require_authenticated_principal

BUILTIN_ENTRYPOINTS = {
    "openresearch.plugins.builtin.molecular_docking.plugin:register": register_docking,
    "openresearch.plugins.builtin.literature_search.plugin:register": register_literature,
    "openresearch.plugins.builtin.protein_analysis.plugin:register": register_protein,
    "openresearch.plugins.builtin.transcriptomics.plugin:register": register_transcriptomics,
    "openresearch.plugins.builtin.report_generation.plugin:register": register_reports,
}


def install_builtin_plugins(app: FastAPI) -> PluginRegistry:
    """Discover, validate and stage approved built-ins behind auth and workspace RBAC."""
    registry = PluginRegistry(
        core_version=app.version,
        route_dependencies=(
            Depends(require_authenticated_principal),
            Depends(require_active_workspace),
        ),
    )
    builtin_directory = Path(__file__).resolve().parent / "builtin"
    registry.discover_directory(builtin_directory)
    registry.validate()
    registry.activate_all(BUILTIN_ENTRYPOINTS)

    # Status is authenticated; it exposes no project data and needs no workspace selection.
    app.include_router(
        create_plugin_status_router(
            registry,
            dependencies=(Depends(require_authenticated_principal),),
        )
    )
    for registration in registry.registrations():
        for router_registration in registration.routers:
            router_registration.mount(app)

    app.state.plugin_registry = registry

    previous_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def plugin_lifespan(application: FastAPI):
        async with previous_lifespan(application):
            await registry.run_startup_health_checks()
            yield

    app.router.lifespan_context = plugin_lifespan
    return registry
