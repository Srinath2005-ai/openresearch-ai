"""Plugin registration contracts and the read-only plugin status router."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol
from urllib.parse import quote

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.params import Depends as DependsSpec
from pydantic import BaseModel, ConfigDict

from openresearch.plugins.context import PluginContext
from openresearch.plugins.errors import PluginRegistrationError
from openresearch.plugins.manifest import CAPABILITY_PATTERN, PluginManifest, parse_semver

if TYPE_CHECKING:
    from openresearch.plugins.registry import PluginRegistry


class ToolDefinition(Protocol):
    """Minimum stable metadata required to associate a typed tool with a plugin."""

    tool_id: str
    plugin_id: str
    version: str
    input_schema: Mapping[str, object]
    output_schema: Mapping[str, object]


ToolHandler = Callable[[PluginContext, Mapping[str, object]], object]
HealthCheck = Callable[[], bool | Awaitable[bool]]


@dataclass(frozen=True, slots=True)
class RouterRegistration:
    """A staged router with the mandatory lifecycle gate for safe mounting."""

    router: APIRouter
    prefix: str
    dependencies: tuple[DependsSpec, ...] = ()

    def mount(self, app: FastAPI) -> None:
        """Mount with lifecycle dependencies; use this instead of raw include_router."""
        app.include_router(
            self.router,
            prefix=self.prefix,
            dependencies=list(self.dependencies),
        )


@dataclass(frozen=True, slots=True)
class ToolRegistration:
    definition: ToolDefinition
    handler: ToolHandler


@dataclass(frozen=True, slots=True)
class PluginRegistration:
    plugin_id: str
    routers: tuple[RouterRegistration, ...]
    capabilities: frozenset[str]
    tools: tuple[ToolRegistration, ...]
    health_checks: tuple[HealthCheck, ...]


class PluginRegistrar:
    """Collect only declared, namespaced plugin contributions for core mounting."""

    def __init__(
        self,
        manifest: PluginManifest,
        *,
        availability_check: Callable[[], bool] | None = None,
        route_dependencies: Sequence[DependsSpec] = (),
    ) -> None:
        self._manifest = manifest
        self._availability_check = availability_check
        self._route_dependencies = tuple(route_dependencies)
        self._routers: list[RouterRegistration] = []
        self._capabilities: set[str] = set()
        self._tools: list[ToolRegistration] = []
        self._health_checks: list[HealthCheck] = []
        self._router_prefixes: set[str] = set()
        self._tool_ids: set[str] = set()

    def _require_plugin_ready(self) -> None:
        """Dynamically gate mounted routes on core-owned lifecycle/readiness state."""
        if self._availability_check is not None and not self._availability_check():
            raise HTTPException(
                status_code=503,
                detail="This plugin is not currently available.",
            )

    @property
    def manifest(self) -> PluginManifest:
        """Read-only manifest metadata for registration code."""
        return self._manifest

    def register_router(self, router: APIRouter, prefix: str = "") -> None:
        """Stage an API router under this plugin's mandatory namespace."""
        if not isinstance(router, APIRouter):
            raise PluginRegistrationError("Plugin routers must be FastAPI APIRouter instances.")
        if prefix and (
            not prefix.startswith("/")
            or prefix.startswith("//")
            or "\\" in prefix
            or ".." in prefix.split("/")
            or "?" in prefix
            or "#" in prefix
        ):
            raise PluginRegistrationError("Plugin router prefix must be a safe relative path.")
        suffix = "/" + prefix.strip("/") if prefix.strip("/") else ""
        plugin_prefix = f"/api/v1/plugins/{quote(self._manifest.id, safe='')}"
        full_prefix = plugin_prefix + suffix
        if full_prefix in self._router_prefixes:
            raise PluginRegistrationError(f"Duplicate router prefix: {full_prefix}")
        self._router_prefixes.add(full_prefix)
        # Core-supplied dependencies enforce actor/project authorization on every route.
        # The lifecycle dependency is additional; it never substitutes for authorization.
        dependencies = self._route_dependencies + (
            (Depends(self._require_plugin_ready),) if self._availability_check is not None else ()
        )
        self._routers.append(
            RouterRegistration(
                router=router,
                prefix=full_prefix,
                dependencies=dependencies,
            )
        )

    def register_capability(self, capability_id: str) -> None:
        """Register a capability only when it is declared in the manifest."""
        if capability_id not in self._manifest.capabilities:
            raise PluginRegistrationError(
                f"Capability '{capability_id}' is not declared by plugin '{self._manifest.id}'."
            )
        if capability_id in self._capabilities:
            raise PluginRegistrationError(f"Duplicate capability registration: {capability_id}")
        self._capabilities.add(capability_id)

    def register_tool(self, tool_definition: ToolDefinition, handler: ToolHandler) -> None:
        """Register a typed tool handler; execution remains owned by the core registry."""
        tool_id = getattr(tool_definition, "tool_id", None)
        owner_id = getattr(tool_definition, "plugin_id", None)
        if not isinstance(tool_id, str) or not isinstance(owner_id, str):
            raise PluginRegistrationError("Tool definition must declare tool_id and plugin_id.")
        expected_prefix = self._manifest.id + "."
        if owner_id != self._manifest.id or not tool_id.startswith(expected_prefix):
            raise PluginRegistrationError("Tool id and owner must be namespaced to this plugin.")
        if not CAPABILITY_PATTERN.fullmatch(tool_id):
            raise PluginRegistrationError("Tool id must use a namespaced identifier.")
        if not callable(handler):
            raise PluginRegistrationError("Tool handler must be callable.")
        for field_name in ("version", "input_schema", "output_schema"):
            if not hasattr(tool_definition, field_name):
                raise PluginRegistrationError(f"Tool definition is missing '{field_name}'.")
        try:
            parse_semver(tool_definition.version)
        except (TypeError, ValueError) as exc:
            raise PluginRegistrationError("Tool version must be semantic versioning.") from exc
        if not isinstance(tool_definition.input_schema, Mapping) or not isinstance(
            tool_definition.output_schema, Mapping
        ):
            raise PluginRegistrationError("Tool input and output schemas must be mappings.")
        if tool_id in self._tool_ids:
            raise PluginRegistrationError(f"Duplicate tool registration: {tool_id}")
        self._tool_ids.add(tool_id)
        self._tools.append(ToolRegistration(definition=tool_definition, handler=handler))

    def register_health_check(self, check: HealthCheck) -> None:
        """Register a side-effect-free readiness check."""
        if not callable(check):
            raise PluginRegistrationError("Health check must be callable.")
        if check in self._health_checks:
            raise PluginRegistrationError("Duplicate health check registration.")
        self._health_checks.append(check)

    def build(self) -> PluginRegistration:
        """Freeze the staged contributions for core-owned application mounting."""
        return PluginRegistration(
            plugin_id=self._manifest.id,
            routers=tuple(self._routers),
            capabilities=frozenset(self._capabilities),
            tools=tuple(self._tools),
            health_checks=tuple(self._health_checks),
        )


class PluginStatus(BaseModel):
    """Non-sensitive plugin status exposed by the read-only API."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    plugin_id: str
    installed: bool
    name: str
    version: str
    description: str
    kind: Literal["platform", "research_capability", "domain_pack"]
    state: Literal[
        "discovered", "validated", "enabled", "disabled", "unavailable", "failed", "incompatible"
    ]
    enabled: bool
    compatible: bool
    ready: bool
    capabilities: tuple[str, ...]
    message: str | None = None


class PluginStatusList(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    plugins: tuple[PluginStatus, ...]


def create_plugin_status_router(
    registry: PluginRegistry, *, dependencies: Sequence[DependsSpec] = ()
) -> APIRouter:
    """Build a read-only ``GET /api/v1/plugins`` router for core inclusion.

    The core application owner is responsible for mounting this router and applying
    its authentication/authorization dependencies. Never expose this endpoint publicly.
    """
    router = APIRouter(prefix="/api/v1/plugins", tags=["plugins"], dependencies=list(dependencies))

    @router.get("", response_model=PluginStatusList)
    async def list_plugins() -> PluginStatusList:
        return PluginStatusList(plugins=registry.list_status())

    return router
