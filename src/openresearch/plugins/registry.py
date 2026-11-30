"""Discovery, compatibility checking, registration, and lifecycle for built-ins."""

from __future__ import annotations

import asyncio
import inspect
import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from fastapi.params import Depends as DependsSpec

from openresearch.plugins.api import PluginRegistrar, PluginRegistration, PluginStatus
from openresearch.plugins.config import PluginEnablementConfig
from openresearch.plugins.errors import DuplicatePluginError, PluginRegistrationError
from openresearch.plugins.manifest import (
    PluginManifest,
    load_manifest,
    parse_semver,
    version_satisfies,
)

PLUGIN_API_VERSION = 1
DEFAULT_CORE_VERSION = "0.2.0"
_LOGGER = logging.getLogger(__name__)


class PluginState(StrEnum):
    DISCOVERED = "discovered"
    VALIDATED = "validated"
    ENABLED = "enabled"
    DISABLED = "disabled"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"
    INCOMPATIBLE = "incompatible"


@dataclass(slots=True)
class _PluginRecord:
    manifest: PluginManifest
    state: PluginState = PluginState.DISCOVERED
    message: str | None = None
    registration: PluginRegistration | None = None
    ready: bool = False


PluginEntrypoint = Callable[[PluginRegistrar], None]


class PluginRegistry:
    """In-memory lifecycle registry for trusted, repository-installed plugins.

    This registry never imports code from manifest values. Callers supply an explicit
    mapping from validated entrypoint strings to already-imported built-in functions.
    """

    def __init__(
        self,
        *,
        core_version: str = DEFAULT_CORE_VERSION,
        api_version: int = PLUGIN_API_VERSION,
        enablement: PluginEnablementConfig | None = None,
        route_dependencies: Sequence[DependsSpec] = (),
        health_check_timeout_seconds: float = 5.0,
    ) -> None:
        parse_semver(core_version)
        if api_version < 1:
            raise ValueError("Plugin API version must be a positive integer.")
        self.core_version = core_version
        self.api_version = api_version
        if health_check_timeout_seconds <= 0:
            raise ValueError("Health-check timeout must be positive.")
        self.enablement = enablement or PluginEnablementConfig.from_env()
        self.route_dependencies = tuple(route_dependencies)
        self.health_check_timeout_seconds = health_check_timeout_seconds
        self._discovery_errors: list[dict[str, str]] = []
        self._records: dict[str, _PluginRecord] = {}
        self._runtime_enablement: dict[str, bool] = {}

    def discover(self, manifest: PluginManifest) -> None:
        """Add a typed manifest to the registry without importing or activating code."""
        existing = self._records.get(manifest.id)
        if existing is not None:
            existing.state = PluginState.FAILED
            existing.message = "Duplicate plugin identifier discovered."
            existing.registration = None
            existing.ready = False
            raise DuplicatePluginError(f"Duplicate plugin id: {manifest.id}")
        self._records[manifest.id] = _PluginRecord(manifest=manifest)

    def discover_directory(self, directory: str | Path) -> tuple[str, ...]:
        """Discover YAML manifests from a core-selected built-in directory."""
        root = Path(directory)
        if not root.is_dir():
            raise FileNotFoundError(f"Built-in plugin directory does not exist: {root}")
        discovered: list[str] = []
        for manifest_path in sorted(root.rglob("plugin.yaml")):
            try:
                manifest = load_manifest(manifest_path)
                self.discover(manifest)
            except Exception as exc:
                # A broken optional plugin must not prevent discovery of healthy peers.
                _LOGGER.warning("Skipping invalid plugin manifest %s: %s", manifest_path, exc)
                self._discovery_errors.append(
                    {"path": str(manifest_path), "error": type(exc).__name__}
                )
                continue
            discovered.append(manifest.id)
        return tuple(discovered)

    @property
    def discovery_errors(self) -> tuple[dict[str, str], ...]:
        """Sanitized diagnostics for manifests that could not be loaded."""
        return tuple(dict(item) for item in self._discovery_errors)

    def validate(self) -> None:
        """Validate API/core compatibility, dependencies, cycles, and enablement."""
        for record in self._records.values():
            if record.state != PluginState.DISCOVERED:
                continue
            manifest = record.manifest
            if manifest.api_version != self.api_version:
                record.state = PluginState.INCOMPATIBLE
                record.message = "Plugin API version is not supported by this core."
            elif not version_satisfies(self.core_version, manifest.core_compatibility):
                record.state = PluginState.INCOMPATIBLE
                record.message = "Plugin does not support this core version."

        visiting: list[str] = []
        visited: set[str] = set()
        cyclic: set[str] = set()

        def detect_cycle(plugin_id: str) -> None:
            if plugin_id in visited:
                return
            if plugin_id in visiting:
                cyclic.update(visiting[visiting.index(plugin_id) :])
                return
            record = self._records.get(plugin_id)
            if record is None:
                return
            visiting.append(plugin_id)
            for dependency in record.manifest.dependencies:
                if dependency.id in self._records:
                    detect_cycle(dependency.id)
            visiting.pop()
            visited.add(plugin_id)

        for plugin_id in self._records:
            detect_cycle(plugin_id)

        for plugin_id in cyclic:
            record = self._records[plugin_id]
            record.state = PluginState.FAILED
            record.message = "Plugin dependency cycle detected."

        resolved: set[str] = set()

        def resolve(plugin_id: str) -> PluginState:
            record = self._records[plugin_id]
            if plugin_id in resolved or record.state != PluginState.DISCOVERED:
                return record.state
            manifest = record.manifest
            for dependency in manifest.dependencies:
                target = self._records.get(dependency.id)
                if target is None:
                    record.state = PluginState.UNAVAILABLE
                    record.message = (
                        f"Required plugin dependency '{dependency.id}' is not installed."
                    )
                    break
                if not version_satisfies(target.manifest.version, dependency.version):
                    record.state = PluginState.INCOMPATIBLE
                    record.message = (
                        f"Installed dependency '{dependency.id}' has an unsupported version."
                    )
                    break
                target_state = resolve(dependency.id)
                if target_state == PluginState.INCOMPATIBLE:
                    record.state = PluginState.INCOMPATIBLE
                    record.message = (
                        f"Required plugin dependency '{dependency.id}' is incompatible."
                    )
                    break
                if target_state not in (PluginState.VALIDATED, PluginState.ENABLED):
                    record.state = PluginState.UNAVAILABLE
                    record.message = (
                        f"Required plugin dependency '{dependency.id}' is not available."
                    )
                    break
            if record.state == PluginState.DISCOVERED:
                if not self._is_enabled(manifest):
                    record.state = PluginState.DISABLED
                    record.message = "Plugin is disabled by built-in configuration."
                else:
                    record.state = PluginState.VALIDATED
                    record.message = None
            resolved.add(plugin_id)
            return record.state

        for plugin_id, record in self._records.items():
            if record.state == PluginState.DISCOVERED:
                resolve(plugin_id)

    def activate_all(self, entrypoints: Mapping[str, PluginEntrypoint]) -> None:
        """Register enabled built-ins in dependency order using a static allowlist."""
        visiting: set[str] = set()
        activated: set[str] = set()

        def activate(plugin_id: str) -> None:
            record = self._records[plugin_id]
            if record.state == PluginState.ENABLED or plugin_id in activated:
                return
            if record.state == PluginState.DISABLED:
                return
            if record.state != PluginState.VALIDATED:
                return
            if plugin_id in visiting:
                record.state = PluginState.FAILED
                record.message = "Plugin dependency cycle detected during activation."
                return
            visiting.add(plugin_id)
            for dependency in record.manifest.dependencies:
                target = self._records.get(dependency.id)
                if target is not None and target.state == PluginState.VALIDATED:
                    activate(dependency.id)
                if target is None or target.state != PluginState.ENABLED:
                    record.state = PluginState.UNAVAILABLE
                    record.message = f"Required plugin dependency '{dependency.id}' is not enabled."
                    visiting.discard(plugin_id)
                    return
            entrypoint_name = record.manifest.backend.entrypoint
            entrypoint = entrypoints.get(entrypoint_name)
            if entrypoint is None:
                record.state = PluginState.FAILED
                record.message = "Trusted built-in entrypoint is not registered with the core."
                visiting.discard(plugin_id)
                return
            registrar = PluginRegistrar(
                record.manifest,
                availability_check=lambda plugin_id=plugin_id: self._route_is_available(plugin_id),
                route_dependencies=self.route_dependencies,
            )
            try:
                result = entrypoint(registrar)
                if inspect.isawaitable(result):
                    raise PluginRegistrationError(
                        "Plugin registration entrypoints must be synchronous."
                    )
                registration = registrar.build()
                self._check_global_conflicts(registration)
            except Exception:
                _LOGGER.exception("Plugin registration failed for %s", plugin_id)
                record.state = PluginState.FAILED
                record.message = "Plugin registration failed."
                record.registration = None
                record.ready = False
                visiting.discard(plugin_id)
                self._mark_dependents_unavailable(plugin_id)
                return
            record.registration = registration
            record.state = PluginState.ENABLED
            record.message = None
            dependencies_ready = all(
                self._records[item.id].ready
                for item in record.manifest.dependencies
                if item.id in self._records
            )
            record.ready = not bool(registration.health_checks) and dependencies_ready
            activated.add(plugin_id)
            visiting.discard(plugin_id)

        for plugin_id in self._records:
            activate(plugin_id)

    def _check_global_conflicts(self, registration: PluginRegistration) -> None:
        for record in self._records.values():
            existing = record.registration
            if existing is None:
                continue
            existing_tool_ids = {item.definition.tool_id for item in existing.tools}
            for item in registration.tools:
                if item.definition.tool_id in existing_tool_ids:
                    raise PluginRegistrationError(
                        f"Tool id is already registered: {item.definition.tool_id}"
                    )
            existing_prefixes = {item.prefix for item in existing.routers}
            for item in registration.routers:
                if item.prefix in existing_prefixes:
                    raise PluginRegistrationError(
                        f"Router prefix is already registered: {item.prefix}"
                    )

    async def check_health(self, plugin_id: str) -> bool:
        """Run side-effect-free checks and permit unavailable plugins to recover."""
        record = self._require_record(plugin_id)
        if record.state not in (PluginState.ENABLED, PluginState.UNAVAILABLE):
            return False
        if record.registration is None:
            return False
        for dependency in record.manifest.dependencies:
            target = self._records.get(dependency.id)
            if target is None or target.state != PluginState.ENABLED or not target.ready:
                record.state = PluginState.UNAVAILABLE
                record.message = f"Required plugin dependency '{dependency.id}' is not ready."
                record.ready = False
                return False
        for check in record.registration.health_checks:
            try:
                if inspect.iscoroutinefunction(check):
                    result = await asyncio.wait_for(
                        check(), timeout=self.health_check_timeout_seconds
                    )
                else:
                    result = await asyncio.wait_for(
                        asyncio.to_thread(check), timeout=self.health_check_timeout_seconds
                    )
                    if inspect.isawaitable(result):
                        result = await asyncio.wait_for(
                            result, timeout=self.health_check_timeout_seconds
                        )
                if not isinstance(result, bool):
                    raise TypeError("Health checks must return bool.")
                if not result:
                    _LOGGER.warning("Plugin health check reported unavailable: %s", plugin_id)
                    record.state = PluginState.UNAVAILABLE
                    record.message = "Plugin health checks reported unavailable."
                    record.ready = False
                    self._mark_dependents_unavailable(plugin_id)
                    return False
            except Exception:
                _LOGGER.exception("Plugin health check failed for %s", plugin_id)
                record.state = PluginState.FAILED
                record.message = "Plugin health check failed."
                record.ready = False
                self._mark_dependents_unavailable(plugin_id)
                return False
        record.state = PluginState.ENABLED
        record.ready = True
        record.message = None
        return True

    async def run_startup_health_checks(self) -> dict[str, bool]:
        """Run registered checks after activation; failures degrade only that plugin.

        The caller should await this from FastAPI lifespan after ``activate_all`` and
        before serving traffic. Each check is bounded by the configured timeout.
        Plugins without checks become ready when activated; dependency readiness is
        still enforced by ``check_health``.
        """
        results: dict[str, bool] = {}
        # Topologically order health checks independently of manifest discovery order.
        # Validation has already rejected dependency cycles; sorting here ensures a
        # dependency's readiness is established before any dependent is evaluated.
        ordered: list[str] = []
        visited: set[str] = set()

        def visit(plugin_id: str) -> None:
            if plugin_id in visited:
                return
            visited.add(plugin_id)
            record = self._records[plugin_id]
            for dependency in record.manifest.dependencies:
                if dependency.id in self._records:
                    visit(dependency.id)
            ordered.append(plugin_id)

        for plugin_id in self._records:
            visit(plugin_id)

        for plugin_id in ordered:
            record = self._records[plugin_id]
            if record.state == PluginState.ENABLED and record.registration is not None:
                results[plugin_id] = await self.check_health(plugin_id)
        return results

    def disable(self, plugin_id: str) -> None:
        """Disable a built-in plugin for this registry instance without deleting data."""
        record = self._require_record(plugin_id)
        self._runtime_enablement[plugin_id] = False
        record.state = PluginState.DISABLED
        record.message = "Plugin is disabled by core configuration."
        record.ready = False
        record.registration = None
        self._mark_dependents_unavailable(plugin_id)

    def get_registration(self, plugin_id: str) -> PluginRegistration | None:
        """Return staged contributions for the core application integration hook."""
        return self._require_record(plugin_id).registration

    def registrations(self) -> tuple[PluginRegistration, ...]:
        """Return all enabled plugin contributions in discovery order."""
        return tuple(
            record.registration
            for record in self._records.values()
            if record.state == PluginState.ENABLED and record.registration is not None
        )

    def list_status(self) -> tuple[PluginStatus, ...]:
        """Return sanitized, immutable status metadata for the read-only API."""
        return tuple(
            PluginStatus(
                plugin_id=record.manifest.id,
                installed=True,
                name=record.manifest.name,
                version=record.manifest.version,
                description=record.manifest.description,
                kind=record.manifest.kind,
                state=record.state.value,
                enabled=self._is_enabled(record.manifest),
                compatible=record.state != PluginState.INCOMPATIBLE,
                ready=record.ready and record.state == PluginState.ENABLED,
                capabilities=(
                    tuple(sorted(record.registration.capabilities))
                    if record.ready
                    and record.state == PluginState.ENABLED
                    and record.registration is not None
                    else ()
                ),
                message=record.message,
            )
            for record in sorted(self._records.values(), key=lambda item: item.manifest.id)
        )

    def state(self, plugin_id: str) -> PluginState:
        return self._require_record(plugin_id).state

    def _is_enabled(self, manifest: PluginManifest) -> bool:
        return self._runtime_enablement.get(manifest.id, self.enablement.is_enabled(manifest))

    def _route_is_available(self, plugin_id: str) -> bool:
        """Return live route availability; health/disable changes take effect immediately."""
        record = self._records.get(plugin_id)
        return bool(
            record is not None
            and record.state == PluginState.ENABLED
            and record.ready
            and self._is_enabled(record.manifest)
        )

    def _mark_dependents_unavailable(self, dependency_id: str) -> None:
        """Degrade already-registered dependents when a dependency stops being ready."""
        pending = [dependency_id]
        visited: set[str] = set()
        while pending:
            unavailable_id = pending.pop()
            if unavailable_id in visited:
                continue
            visited.add(unavailable_id)
            for plugin_id, record in self._records.items():
                if any(item.id == unavailable_id for item in record.manifest.dependencies):
                    if record.state in (PluginState.ENABLED, PluginState.VALIDATED):
                        record.state = PluginState.UNAVAILABLE
                        record.message = (
                            f"Required plugin dependency '{unavailable_id}' is not available."
                        )
                        record.ready = False
                    pending.append(plugin_id)

    def _require_record(self, plugin_id: str) -> _PluginRecord:
        try:
            return self._records[plugin_id]
        except KeyError as exc:
            raise KeyError(f"Plugin '{plugin_id}' is not discovered.") from exc
