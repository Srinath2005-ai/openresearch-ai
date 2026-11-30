"""Restricted, project-scoped service context provided to plugin handlers."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ActorIdentity:
    """Verified identity data supplied by the core authentication layer."""

    actor_id: str
    roles: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class ProjectScope:
    """A project/workspace scope already authorized by the core."""

    project_id: str
    workspace_id: str


@dataclass(frozen=True, slots=True)
class ResourceBudget:
    """Bounded resource allocation for one plugin operation."""

    cpu_class: str = "light"
    memory_mb: int = 256
    max_execution_seconds: int = 30


class CancellationToken(Protocol):
    """Minimal cancellation signal; plugins do not receive worker/process handles."""

    @property
    def cancelled(self) -> bool: ...

    def raise_if_cancelled(self) -> None: ...


class ModelGatewayPort(Protocol):
    """Provider-neutral model access; implementations enforce core data policy."""

    async def invoke(self, task: str, payload: Mapping[str, object]) -> Mapping[str, object]: ...


class ScopedArtifactStore(Protocol):
    """Opaque artifact operations already bound to the active project scope."""

    def put_bytes(
        self,
        *,
        name: str,
        media_type: str,
        content: bytes,
        metadata: Mapping[str, object] | None = None,
    ) -> str: ...

    def get_bytes(self, artifact_id: str) -> bytes: ...


class ApprovalServicePort(Protocol):
    """Core approval gate; plugins cannot create or bypass approval decisions."""

    def require_approved(self, operation: str, parameters: Mapping[str, object]) -> None: ...


class AuditLoggerPort(Protocol):
    """Core-owned audit sink; plugin handlers receive no direct database access."""

    def record(self, event_type: str, details: Mapping[str, object]) -> None: ...


def _freeze(value: object) -> object:
    """Recursively freeze JSON-like configuration values before plugin exposure."""
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    if isinstance(value, set):
        return frozenset(_freeze(item) for item in value)
    return value


@dataclass(frozen=True, slots=True)
class PluginContext:
    """Restricted runtime context injected by the core for a single operation.

    Deliberately absent: raw database connections, filesystem roots, secret stores,
    subprocess APIs, and arbitrary network clients. Service adapters must be scoped
    to ``project`` and must enforce core policy.
    """

    actor: ActorIdentity
    project: ProjectScope
    configuration: Mapping[str, object] = field(default_factory=dict)
    model_gateway: ModelGatewayPort | None = None
    artifact_store: ScopedArtifactStore | None = None
    approval_service: ApprovalServicePort | None = None
    audit_logger: AuditLoggerPort | None = None
    resource_budget: ResourceBudget = field(default_factory=ResourceBudget)
    cancellation: CancellationToken | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "configuration", _freeze(self.configuration))
