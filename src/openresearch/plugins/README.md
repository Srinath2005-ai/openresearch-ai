# Backend plugin framework

This package implements the first, trusted-built-in increment of the plugin architecture.
It does **not** install third-party packages, import a module named by untrusted YAML,
execute uploaded code, or create a second orchestrator.

## Manifest discovery and validation

Each built-in plugin directory contains a `plugin.yaml`. Load it with
`openresearch.plugins.load_manifest(path)` or discover a core-selected built-in directory
with `PluginRegistry.discover_directory(path)`. YAML is parsed with `yaml.safe_load`, then
validated as a strict Pydantic model (`extra="forbid"`). The manifest requires stable
reverse-DNS identity, semantic version, API/core compatibility, backend/frontend entrypoint
metadata, configuration schema reference, capabilities, permissions, dependencies, resource
limits, data-handling declarations, and an enablement default.

Version ranges use `*` or comma/space-separated semantic-version comparators, for example
`>=0.2.0 <1.0.0`. The framework intentionally does not implement every npm/Python range
operator; unsupported expressions fail manifest validation instead of being guessed.

## Core-owned bootstrap hook

The integration owner should create and retain one registry during application construction:

```python
from openresearch.plugins import PluginRegistry, create_plugin_status_router

registry = PluginRegistry(core_version="0.2.0")
registry.discover_directory("src/openresearch/plugins/builtin")
registry.validate()

# Import trusted built-in modules in core-owned code, then pass only these exact
# registration callables. Manifest strings are never passed to importlib.
entrypoints = {
    "openresearch.plugins.builtin.voice.plugin:register": voice_register,
}
registry.activate_all(entrypoints)

app.include_router(create_plugin_status_router(registry))
for contribution in registry.registrations():
    for route in contribution.routers:
        route.mount(app)  # includes the lifecycle/readiness gate
```

The `GET /api/v1/plugins` router is intentionally returned separately: this workstream does
not edit `src/openresearch/api/app.py`. The core app owner must mount the status router and
mount each collected plugin router. Tool contributions are exposed through
`registry.registrations()` for an adapter into the core tool registry; this framework does
not execute tools or implement orchestration. Registration happens only after manifest and
dependency validation.

## Enablement

- `OPENRESEARCH_ENABLED_PLUGINS=openresearch.voice,openresearch.molecular_docking` sets an
  allowlist. Only those built-ins are enabled.
- `OPENRESEARCH_DISABLED_PLUGINS=openresearch.voice` disables listed built-ins and overrides
  the allowlist.
- When no allowlist is set, each manifest's `enabled_by_default` setting applies.

The denylist takes precedence. These controls change availability only; they do not delete
plugin data, artifacts, approvals, or audit history.

## Lifecycle and safety

The registry reports `discovered`, `validated`, `enabled`, `disabled`, `unavailable`,
`failed`, and `incompatible`. Missing dependencies become unavailable; version/API/core
mismatches become incompatible; dependency cycles or registration/health exceptions fail
closed. Health checks return a boolean and are expected to be side-effect-free. A false result
marks a plugin unavailable; an exception marks it failed.

`PluginRegistrar` accepts only FastAPI `APIRouter` instances, manifest-declared capabilities,
namespaced typed tool definitions and callable health checks. Routers are always mounted under
`/api/v1/plugins/{plugin_id}`. Tool handlers receive a core-constructed `PluginContext` with
verified actor/project scope and narrow service ports; it deliberately has no raw database,
secret-store, unrestricted filesystem, subprocess, or direct provider-credential access.

The status endpoint exposes installed metadata and readiness only. Authentication and
project/workspace authorization remain core responsibilities. The existing prototype does not
yet provide production multi-user authorization; do not expose this API publicly without the
core app's appropriate deployment and authorization controls.

## Integration dependencies

1. The integration lead must call the bootstrap hook above from `create_app` and mount the
   routers/status endpoint; this workstream deliberately leaves `app.py` untouched.
2. The core tool registry must adapt the framework's `ToolDefinition`/handler contributions;
   tool execution, approval binding, model/data policy, and orchestration remain core-owned.
3. Identity, project scope, model gateway, artifact store, approval and audit adapters must
   implement the narrow service ports in `context.py` before plugins can use them.
4. Feature workstreams must add actual built-in manifests and trusted registration functions
   before the status API will report enabled plugins.
5. `PyYAML` is declared as a runtime dependency in `pyproject.toml`; YAML discovery uses
   `yaml.safe_load` and does not import executable code from manifests.


## Minimum framework revision: security and lifecycle boundaries

### Core route authorization

`PluginRegistry` accepts `route_dependencies`, a sequence of core-owned FastAPI
`Depends(...)` declarations. These are applied to every plugin router when it is
registered. The core must supply its authenticated-actor and workspace/project
authorization dependencies; plugin-provided dependencies are additive and cannot
replace them. The status router separately accepts `dependencies=` and must be
mounted with the same core authentication policy. The lifecycle readiness gate is
not an authorization mechanism.

### Discovery fault isolation

`discover_directory()` processes manifests independently. Invalid YAML, schema
errors, and duplicate identifiers are logged and recorded in the sanitized
`discovery_errors` collection; scanning continues for other manifests. A missing
root directory remains a deployment/configuration error and raises immediately.

### Startup health checks

The startup sequence is: discover -> validate -> activate trusted entrypoints ->
await `run_startup_health_checks()` from FastAPI lifespan -> begin serving requests.
Health checks are side-effect-free readiness probes. Sync checks run in a worker
thread; async checks are awaited. Each check is bounded by the registry's
`health_check_timeout_seconds` (default 5 seconds). A false result marks the plugin
unavailable; an exception or timeout marks it failed. Dependents are degraded and
routes fail closed with HTTP 503. The registry reports plugin readiness separately
from enabled state. Re-checking an unavailable plugin can restore readiness.

### Explicitly deferred architecture work

**Tool permission enforcement is deferred.** Manifests currently validate and
retain permission declarations, but the framework does not yet evaluate actor,
workspace, project, data-class, destination, or approval policy at tool invocation.
`ToolRegistration` is metadata plus a handler reference only. The core tool registry
must enforce permissions and approvals before execution; do not expose registered
tools to the orchestrator until that integration exists. A follow-up contract must
bind permission decisions to the authenticated actor, project scope, tool/version,
canonical input hash, data classes, external destinations, and approval expiry.

**Plugin migrations are deferred.** There is no migration registrar, migration
runner, persistence ledger, rollback policy, or startup ordering contract in this
increment. Plugins must not perform schema changes during registration or startup.
Plugin-owned schema changes remain blocked until core migration coordination defines
namespaced, versioned, idempotent migrations, transactional/retry behavior, ownership,
and backup/restore expectations. Existing core migrations remain core-owned.


### Status DTO compatibility

The status endpoint uses `plugin_id`, `installed`, `enabled`, `compatible`, `ready`, and `state` for the React host contract. `installed` is true for every discovered registry record; `enabled` reflects core configuration; `compatible` is false for manifests rejected as incompatible; `state` and `ready` describe runtime lifecycle and readiness.

Startup health checks are evaluated in dependency-first topological order, regardless of manifest discovery order. The registry validates dependency cycles before activation, so the startup ordering pass can safely traverse the validated dependency graph.
