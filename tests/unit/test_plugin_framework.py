from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from openresearch.plugins import (
    PluginEnablementConfig,
    PluginManifest,
    PluginRegistrar,
    PluginRegistry,
    PluginState,
    create_plugin_status_router,
    load_manifest,
)
from openresearch.plugins.errors import (
    DuplicatePluginError,
    PluginManifestError,
    PluginRegistrationError,
)


def manifest_payload(plugin_id: str = "openresearch.example", **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "manifest_version": 1,
        "id": plugin_id,
        "name": "Example plugin",
        "version": "1.2.3",
        "api_version": 1,
        "description": "A test plugin for the backend framework.",
        "kind": "research_capability",
        "core_compatibility": ">=0.2.0 <1.0.0",
        "backend": {"entrypoint": "plugin:register"},
        "frontend": {"entrypoint": "frontend/src/plugins/example/index.tsx"},
        "capabilities": ["example.lookup"],
        "permissions": ["project.read"],
        "dependencies": [],
        "configuration": {"schema": "config:ExampleConfig"},
        "resources": {
            "cpu_class": "light",
            "memory_mb": 256,
            "network": "none",
            "max_execution_seconds": 30,
        },
        "data_handling": {"data_classes": ["public_metadata"], "external_destinations": []},
        "enabled_by_default": True,
    }
    payload.update(overrides)
    return payload


def make_manifest(plugin_id: str = "openresearch.example", **overrides: Any) -> PluginManifest:
    return PluginManifest.model_validate(manifest_payload(plugin_id, **overrides))


@dataclass(frozen=True)
class ExampleTool:
    tool_id: str
    plugin_id: str
    version: str = "1.0.0"
    input_schema: dict[str, object] | None = None
    output_schema: dict[str, object] | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "input_schema", self.input_schema or {"type": "object"})
        object.__setattr__(self, "output_schema", self.output_schema or {"type": "object"})


def test_load_manifest_from_yaml(tmp_path: Path) -> None:
    manifest_file = tmp_path / "plugin.yaml"
    manifest_file.write_text(
        """manifest_version: 1
id: openresearch.example
name: Example plugin
version: 1.2.3
api_version: 1
description: A YAML-loaded plugin.
kind: research_capability
core_compatibility: ">=0.2.0 <1.0.0"
backend:
  entrypoint: plugin:register
frontend:
  entrypoint: frontend/src/plugins/example/index.tsx
capabilities: [example.lookup]
permissions: [project.read]
dependencies: []
configuration:
  schema: config:ExampleConfig
resources:
  cpu_class: light
  memory_mb: 256
  network: none
  max_execution_seconds: 30
data_handling:
  data_classes: [public_metadata]
  external_destinations: []
enabled_by_default: true
""",
        encoding="utf-8",
    )

    manifest = load_manifest(manifest_file)

    assert manifest.id == "openresearch.example"
    assert manifest.capabilities == ("example.lookup",)
    assert manifest.resources.memory_mb == 256


def test_manifest_rejects_unknown_fields_and_bad_identifiers() -> None:
    with pytest.raises(ValidationError):
        make_manifest(extra_field="not allowed")
    with pytest.raises(ValidationError):
        make_manifest("Example")
    with pytest.raises(ValidationError):
        make_manifest(capabilities=["not a capability"])
    with pytest.raises(ValidationError):
        make_manifest(version="1.2")
    with pytest.raises(ValidationError):
        make_manifest(core_compatibility="latest")


def test_manifest_rejects_duplicate_dependencies_and_capabilities() -> None:
    with pytest.raises(ValidationError):
        make_manifest(capabilities=["example.lookup", "example.lookup"])
    with pytest.raises(ValidationError):
        make_manifest(
            dependencies=[
                {"id": "openresearch.shared", "version": "*"},
                {"id": "openresearch.shared", "version": ">=1.0.0"},
            ]
        )


def test_load_manifest_uses_safe_yaml_and_reports_invalid_file(tmp_path: Path) -> None:
    manifest_file = tmp_path / "plugin.yaml"
    manifest_file.write_text("!!python/object/apply:os.system ['echo unsafe']", encoding="utf-8")
    with pytest.raises(PluginManifestError):
        load_manifest(manifest_file)


def test_registry_rejects_duplicate_plugin_ids() -> None:
    registry = PluginRegistry()
    registry.discover(make_manifest())
    with pytest.raises(DuplicatePluginError):
        registry.discover(make_manifest())
    assert registry.state("openresearch.example") is PluginState.FAILED


def test_registry_marks_api_and_core_incompatibility() -> None:
    api_registry = PluginRegistry(api_version=2)
    api_registry.discover(make_manifest())
    api_registry.validate()
    assert api_registry.state("openresearch.example") is PluginState.INCOMPATIBLE

    core_registry = PluginRegistry(core_version="1.2.0")
    core_registry.discover(make_manifest())
    core_registry.validate()
    assert core_registry.state("openresearch.example") is PluginState.INCOMPATIBLE


def test_registry_marks_missing_and_incompatible_dependencies() -> None:
    missing = PluginRegistry()
    missing.discover(make_manifest(dependencies=[{"id": "openresearch.missing", "version": "*"}]))
    missing.validate()
    assert missing.state("openresearch.example") is PluginState.UNAVAILABLE

    incompatible = PluginRegistry()
    incompatible.discover(
        make_manifest(dependencies=[{"id": "openresearch.shared", "version": ">=2.0.0"}])
    )
    incompatible.discover(make_manifest("openresearch.shared", version="1.4.0"))
    incompatible.validate()
    assert incompatible.state("openresearch.shared") is PluginState.VALIDATED
    assert incompatible.state("openresearch.example") is PluginState.INCOMPATIBLE


def test_registry_fails_dependency_cycles() -> None:
    registry = PluginRegistry()
    registry.discover(
        make_manifest("openresearch.first", dependencies=[{"id": "openresearch.second"}])
    )
    registry.discover(
        make_manifest("openresearch.second", dependencies=[{"id": "openresearch.first"}])
    )
    registry.validate()
    assert registry.state("openresearch.first") is PluginState.FAILED
    assert registry.state("openresearch.second") is PluginState.FAILED


def test_builtin_enablement_allowlist_and_denylist() -> None:
    config = PluginEnablementConfig(
        enabled_plugins=frozenset({"openresearch.example", "openresearch.other"}),
        disabled_plugins=frozenset({"openresearch.other"}),
    )
    registry = PluginRegistry(enablement=config)
    registry.discover(make_manifest())
    registry.discover(make_manifest("openresearch.other"))
    registry.validate()
    assert registry.state("openresearch.example") is PluginState.VALIDATED
    assert registry.state("openresearch.other") is PluginState.DISABLED

    env_config = PluginEnablementConfig.from_env(
        {
            "OPENRESEARCH_ENABLED_PLUGINS": "openresearch.example, openresearch.other",
            "OPENRESEARCH_DISABLED_PLUGINS": "openresearch.other",
        }
    )
    assert env_config.enabled_plugins == frozenset({"openresearch.example", "openresearch.other"})
    assert env_config.disabled_plugins == frozenset({"openresearch.other"})


def test_registrar_namespaces_router_and_accepts_declared_capability() -> None:
    manifest = make_manifest()
    registrar = PluginRegistrar(manifest)
    router = APIRouter()

    @router.get("/ping")
    def ping() -> dict[str, str]:
        return {"status": "ok"}

    registrar.register_router(router, prefix="/v1")
    registrar.register_capability("example.lookup")
    registration = registrar.build()

    assert registration.routers[0].prefix == "/api/v1/plugins/openresearch.example/v1"
    assert registration.capabilities == frozenset({"example.lookup"})


def test_registrar_rejects_undeclared_capabilities_and_unsafe_prefixes() -> None:
    registrar = PluginRegistrar(make_manifest())
    with pytest.raises(PluginRegistrationError):
        registrar.register_capability("example.execute")
    with pytest.raises(PluginRegistrationError):
        registrar.register_router(APIRouter(), prefix="/../admin")


def test_registrar_checks_tool_namespace_and_uniqueness() -> None:
    registrar = PluginRegistrar(make_manifest())
    tool = ExampleTool("openresearch.example.lookup", "openresearch.example")
    registrar.register_tool(tool, lambda _ctx, _payload: {"ok": True})
    with pytest.raises(PluginRegistrationError):
        registrar.register_tool(tool, lambda _ctx, _payload: {"ok": True})
    with pytest.raises(PluginRegistrationError):
        registrar.register_tool(
            ExampleTool("other.lookup", "openresearch.example"),
            lambda _ctx, _payload: {},
        )


def test_registry_activation_is_allowlisted_and_registration_failure_isolated() -> None:
    good = make_manifest()
    bad = make_manifest("openresearch.bad", backend={"entrypoint": "bad:register"})
    registry = PluginRegistry()
    registry.discover(good)
    registry.discover(bad)
    registry.validate()

    def register_good(registrar: PluginRegistrar) -> None:
        registrar.register_capability("example.lookup")

    def register_bad(_registrar: PluginRegistrar) -> None:
        raise RuntimeError("internal details should not be exposed")

    registry.activate_all({"plugin:register": register_good, "bad:register": register_bad})

    assert registry.state("openresearch.example") is PluginState.ENABLED
    assert registry.state("openresearch.bad") is PluginState.FAILED
    assert registry.get_registration("openresearch.bad") is None
    failed_status = next(
        item for item in registry.list_status() if item.plugin_id == "openresearch.bad"
    )
    assert failed_status.message == "Plugin registration failed."


def test_registry_dependency_is_activated_before_dependent() -> None:
    registry = PluginRegistry()
    registry.discover(make_manifest("openresearch.base"))
    registry.discover(
        make_manifest(
            "openresearch.child",
            backend={"entrypoint": "child:register"},
            dependencies=[{"id": "openresearch.base"}],
        )
    )
    registry.validate()
    called: list[str] = []

    def register_base(_registrar: PluginRegistrar) -> None:
        called.append("base")

    def register_child(_registrar: PluginRegistrar) -> None:
        called.append("child")

    registry.activate_all({"plugin:register": register_base, "child:register": register_child})
    assert called == ["base", "child"]
    assert registry.state("openresearch.child") is PluginState.ENABLED


def test_health_check_controls_readiness_and_allows_recovery() -> None:
    registry = PluginRegistry()
    registry.discover(make_manifest())
    registry.validate()
    health_states = iter([False, True])

    def register(registrar: PluginRegistrar) -> None:
        registrar.register_health_check(lambda: next(health_states))

    registry.activate_all({"plugin:register": register})
    status_before = registry.list_status()[0]
    assert status_before.state == "enabled"
    assert status_before.ready is False

    assert asyncio_run(registry.check_health("openresearch.example")) is False
    assert registry.state("openresearch.example") is PluginState.UNAVAILABLE
    assert registry.list_status()[0].ready is False
    assert asyncio_run(registry.check_health("openresearch.example")) is True
    assert registry.state("openresearch.example") is PluginState.ENABLED
    assert registry.list_status()[0].ready is True


def asyncio_run(awaitable: Any) -> Any:
    import asyncio

    return asyncio.run(awaitable)


def test_async_health_check_and_status_endpoint() -> None:
    registry = PluginRegistry()
    registry.discover(make_manifest())
    registry.validate()

    async def ready() -> bool:
        return True

    def register(registrar: PluginRegistrar) -> None:
        registrar.register_capability("example.lookup")
        registrar.register_health_check(ready)

    registry.activate_all({"plugin:register": register})
    assert asyncio_run(registry.check_health("openresearch.example")) is True

    app = FastAPI()
    app.include_router(create_plugin_status_router(registry))
    client = TestClient(app)
    response = client.get("/api/v1/plugins")
    assert response.status_code == 200
    body = response.json()
    plugin = body["plugins"][0]
    # Contract asserted against the React host's required DTO fields.
    assert {"plugin_id", "installed", "enabled", "compatible", "ready", "state"} <= plugin.keys()
    assert plugin["plugin_id"] == "openresearch.example"
    assert plugin["installed"] is True
    assert plugin["enabled"] is True
    assert plugin["compatible"] is True
    assert plugin["state"] == "enabled"
    assert plugin["ready"] is True
    assert "id" not in plugin
    assert "configured_enabled" not in plugin
    assert client.post("/api/v1/plugins").status_code == 405


def test_health_failure_degrades_dependents_and_recovery_restores_them() -> None:
    registry = PluginRegistry()
    registry.discover(make_manifest("openresearch.base"))
    registry.discover(
        make_manifest(
            "openresearch.child",
            backend={"entrypoint": "child:register"},
            dependencies=[{"id": "openresearch.base"}],
        )
    )
    registry.validate()
    health_states = iter([False, True])

    def register_base(registrar: PluginRegistrar) -> None:
        registrar.register_health_check(lambda: next(health_states))

    def register_child(_registrar: PluginRegistrar) -> None:
        return None

    registry.activate_all({"plugin:register": register_base, "child:register": register_child})
    assert registry.state("openresearch.child") is PluginState.ENABLED
    assert asyncio_run(registry.check_health("openresearch.base")) is False
    assert registry.state("openresearch.child") is PluginState.UNAVAILABLE
    assert asyncio_run(registry.check_health("openresearch.base")) is True
    assert asyncio_run(registry.check_health("openresearch.child")) is True
    assert registry.state("openresearch.child") is PluginState.ENABLED


def test_health_exception_marks_plugin_failed() -> None:
    registry = PluginRegistry()
    registry.discover(make_manifest())
    registry.validate()

    def register(registrar: PluginRegistrar) -> None:
        def fail() -> bool:
            raise RuntimeError("sensitive implementation detail")

        registrar.register_health_check(fail)

    registry.activate_all({"plugin:register": register})
    assert asyncio_run(registry.check_health("openresearch.example")) is False
    status = registry.list_status()[0]
    assert status.state == "failed"
    assert status.message == "Plugin health check failed."


def test_disable_updates_read_only_status_and_removes_registration() -> None:
    registry = PluginRegistry()
    registry.discover(make_manifest())
    registry.validate()
    registry.activate_all({"plugin:register": lambda _registrar: None})
    assert registry.state("openresearch.example") is PluginState.ENABLED

    registry.disable("openresearch.example")
    status = registry.list_status()[0]
    assert status.enabled is False
    assert status.installed is True
    assert status.compatible is True
    assert status.state == "disabled"
    assert registry.get_registration("openresearch.example") is None


def test_status_endpoint_handles_empty_registry() -> None:
    app = FastAPI()
    app.include_router(create_plugin_status_router(PluginRegistry()))
    response = TestClient(app).get("/api/v1/plugins")
    assert response.status_code == 200
    assert response.json() == {"plugins": []}


def test_status_endpoint_handles_non_empty_registry_contract() -> None:
    registry = PluginRegistry()
    registry.discover(make_manifest())
    registry.validate()
    registry.activate_all({"plugin:register": lambda _registrar: None})

    app = FastAPI()
    app.include_router(create_plugin_status_router(registry))
    response = TestClient(app).get("/api/v1/plugins")

    assert response.status_code == 200
    body = response.json()
    assert len(body["plugins"]) == 1
    plugin = body["plugins"][0]
    assert set(plugin) == {
        "plugin_id",
        "installed",
        "name",
        "version",
        "description",
        "kind",
        "state",
        "enabled",
        "compatible",
        "ready",
        "capabilities",
        "message",
    }
    assert plugin["plugin_id"] == "openresearch.example"
    assert plugin["installed"] is True
    assert plugin["enabled"] is True
    assert plugin["compatible"] is True
    assert plugin["ready"] is True
    assert plugin["state"] == "enabled"


def test_context_has_no_raw_database_or_filesystem_handles() -> None:
    from openresearch.plugins.context import ActorIdentity, PluginContext, ProjectScope

    context = PluginContext(
        actor=ActorIdentity(actor_id="researcher-1", roles=frozenset({"researcher"})),
        project=ProjectScope(project_id="project-1", workspace_id="workspace-1"),
        configuration={"mode": "local"},
    )
    assert context.project.project_id == "project-1"
    assert context.configuration["mode"] == "local"
    with pytest.raises(TypeError):
        context.configuration["mode"] = "remote"  # type: ignore[index]
    assert not hasattr(context, "database_connection")
    assert not hasattr(context, "filesystem_root")


def test_context_recursively_freezes_nested_configuration() -> None:
    from openresearch.plugins.context import ActorIdentity, PluginContext, ProjectScope

    context = PluginContext(
        actor=ActorIdentity(actor_id="researcher-1"),
        project=ProjectScope(project_id="project-1", workspace_id="workspace-1"),
        configuration={"settings": {"allowed": ["local"]}},
    )
    with pytest.raises(TypeError):
        context.configuration["settings"]["allowed"] = ("remote",)  # type: ignore[index]


def test_mounted_plugin_routes_are_gated_by_live_lifecycle_state() -> None:
    registry = PluginRegistry()
    registry.discover(make_manifest())
    registry.validate()

    def register(registrar: PluginRegistrar) -> None:
        router = APIRouter()

        @router.get("/ping")
        def ping() -> dict[str, str]:
            return {"status": "ok"}

        registrar.register_router(router)

    registry.activate_all({"plugin:register": register})
    app = FastAPI()
    for contribution in registry.registrations():
        for route in contribution.routers:
            route.mount(app)
    client = TestClient(app)

    endpoint = "/api/v1/plugins/openresearch.example/ping"
    assert client.get(endpoint).status_code == 200
    registry.disable("openresearch.example")
    response = client.get(endpoint)
    assert response.status_code == 503
    assert response.json()["detail"] == "This plugin is not currently available."


def test_routes_remain_gated_until_health_checks_pass() -> None:
    registry = PluginRegistry()
    registry.discover(make_manifest())
    registry.validate()

    def register(registrar: PluginRegistrar) -> None:
        router = APIRouter()
        router.add_api_route("/ping", lambda: {"status": "ok"}, methods=["GET"])
        registrar.register_router(router)
        registrar.register_health_check(lambda: False)

    registry.activate_all({"plugin:register": register})
    app = FastAPI()
    for contribution in registry.registrations():
        for route in contribution.routers:
            route.mount(app)
    response = TestClient(app).get("/api/v1/plugins/openresearch.example/ping")
    assert response.status_code == 503


def test_dependent_plugin_stays_unready_until_dependency_health_passes() -> None:
    registry = PluginRegistry()
    registry.discover(make_manifest("openresearch.base"))
    registry.discover(
        make_manifest(
            "openresearch.child",
            backend={"entrypoint": "child:register"},
            dependencies=[{"id": "openresearch.base"}],
        )
    )
    registry.validate()
    health_states = iter([True])

    def register_base(registrar: PluginRegistrar) -> None:
        registrar.register_health_check(lambda: next(health_states))

    registry.activate_all(
        {"plugin:register": register_base, "child:register": lambda _registrar: None}
    )
    child_status = next(
        item for item in registry.list_status() if item.plugin_id == "openresearch.child"
    )
    assert child_status.state == "enabled"
    assert child_status.ready is False

    assert asyncio_run(registry.check_health("openresearch.base")) is True
    assert asyncio_run(registry.check_health("openresearch.child")) is True
    child_status = next(
        item for item in registry.list_status() if item.plugin_id == "openresearch.child"
    )
    assert child_status.ready is True


def test_discovery_skips_invalid_manifest_and_continues(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "plugin.yaml").write_text("not: [valid", encoding="utf-8")
    (tmp_path / "b" / "plugin.yaml").write_text(
        __import__("yaml").safe_dump(manifest_payload()), encoding="utf-8"
    )
    registry = PluginRegistry()
    assert registry.discover_directory(tmp_path) == ("openresearch.example",)
    assert len(registry.discovery_errors) == 1
    assert registry.discovery_errors[0]["error"] == "PluginManifestError"


def test_core_route_dependencies_are_applied_to_plugin_router() -> None:
    from fastapi import Depends, HTTPException

    def require_actor() -> None:
        raise HTTPException(status_code=401, detail="unauthorized")

    registry = PluginRegistry(route_dependencies=(Depends(require_actor),))
    registry.discover(make_manifest())
    registry.validate()

    def register(registrar: PluginRegistrar) -> None:
        router = APIRouter()
        router.add_api_route("/ping", lambda: {"ok": True}, methods=["GET"])
        registrar.register_router(router)

    registry.activate_all({"plugin:register": register})
    app = FastAPI()
    for item in registry.registrations():
        for route in item.routers:
            route.mount(app)
    response = TestClient(app).get("/api/v1/plugins/openresearch.example/ping")
    assert response.status_code == 401


def test_startup_health_checks_run_and_timeout() -> None:
    async def scenario() -> None:
        registry = PluginRegistry(health_check_timeout_seconds=0.01)
        registry.discover(make_manifest())
        registry.validate()

        async def too_slow() -> bool:
            import asyncio

            await asyncio.sleep(0.1)
            return True

        def register(registrar: PluginRegistrar) -> None:
            registrar.register_health_check(too_slow)

        registry.activate_all({"plugin:register": register})
        result = await registry.run_startup_health_checks()
        assert result == {"openresearch.example": False}
        assert registry.state("openresearch.example") is PluginState.FAILED
        assert registry.list_status()[0].ready is False

    asyncio_run(scenario())


def test_status_distinguishes_configured_enablement_from_runtime_state() -> None:
    registry = PluginRegistry()
    registry.discover(make_manifest())
    registry.validate()
    status = registry.list_status()[0]
    assert status.enabled is True
    assert status.installed is True
    assert status.compatible is True
    assert status.state == "validated"


def test_startup_health_checks_follow_dependency_order_not_discovery_order() -> None:
    async def scenario() -> None:
        registry = PluginRegistry()
        # Deliberately discover child before its dependency.
        registry.discover(
            make_manifest(
                "openresearch.child",
                backend={"entrypoint": "child:register"},
                dependencies=[{"id": "openresearch.base"}],
            )
        )
        registry.discover(make_manifest("openresearch.base"))
        registry.validate()
        checked: list[str] = []

        def register_child(registrar: PluginRegistrar) -> None:
            registrar.register_health_check(lambda: checked.append("child") is None)

        def register_base(registrar: PluginRegistrar) -> None:
            registrar.register_health_check(lambda: checked.append("base") is None)

        registry.activate_all({"child:register": register_child, "plugin:register": register_base})
        results = await registry.run_startup_health_checks()
        assert checked == ["base", "child"]
        assert results == {"openresearch.base": True, "openresearch.child": True}
        status = {item.plugin_id: item for item in registry.list_status()}
        assert status["openresearch.base"].ready is True
        assert status["openresearch.child"].ready is True

    asyncio_run(scenario())
