"""Hybrid provider-neutral model gateway with policy-aware routing and audit events."""

from __future__ import annotations

import asyncio
import inspect
import logging
import os
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, TypeVar
from urllib.parse import urlparse

from pydantic import BaseModel

from openresearch.contracts.model import ModelDataPolicy
from openresearch.llm.openai_compatible import (
    ModelConfigurationError,
    ModelGatewayError,
    OpenAICompatibleChatModel,
)

ResponseT = TypeVar("ResponseT", bound=BaseModel)
logger = logging.getLogger("openresearch.model_gateway")


class ModelTask(StrEnum):
    """Capability class requested from a provider."""

    QUICK_CHAT = "quick_chat"
    STRUCTURED_PLANNING = "structured_planning"
    EVIDENCE_SYNTHESIS = "evidence_synthesis"
    EMBEDDINGS = "embeddings"


class ProviderKind(StrEnum):
    LOCAL = "local"
    CLOUD = "cloud"


@dataclass(frozen=True, slots=True)
class ModelRequestContext:
    """Trusted policy context supplied by application services, never by chat payloads."""

    data_policy: ModelDataPolicy = ModelDataPolicy.LOCAL_ONLY
    approved_cloud_providers: frozenset[str] = frozenset()
    project_id: str | None = None


@dataclass(frozen=True, slots=True)
class ModelCallEvent:
    """Non-sensitive routing and performance metadata for one provider attempt."""

    provider_id: str
    model: str
    task: ModelTask
    data_policy: ModelDataPolicy
    route_reason: str
    outcome: str
    latency_ms: int
    error_type: str | None = None
    usage: dict[str, int] | None = None


class ChatModelProvider(Protocol):
    """Provider adapter contract consumed by the gateway."""

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[ResponseT],
    ) -> ResponseT: ...

    async def complete_text(
        self,
        *,
        messages: list[dict[str, str]],
        system_prompt: str,
    ) -> str: ...

    def stream_text(
        self,
        *,
        messages: list[dict[str, str]],
        system_prompt: str,
    ) -> AsyncIterator[str]: ...


@dataclass(frozen=True, slots=True)
class ProviderRoute:
    """A configured provider and the tasks it has been evaluated/configured to serve."""

    provider_id: str
    kind: ProviderKind
    model: str
    adapter: ChatModelProvider
    tasks: frozenset[ModelTask]
    priority: int = 100


AuditCallback = Callable[[ModelCallEvent], None | Awaitable[None]]


class HybridModelGateway:
    """Routes model tasks to configured local/cloud providers under a data policy.

    The default context is local-only. Cloud calls require an explicit trusted
    application context or a deliberate server-operator environment setting.
    Fallback candidates are filtered by the same policy before any prompt is sent.
    """

    def __init__(
        self,
        providers: Sequence[ProviderRoute],
        *,
        default_context: ModelRequestContext | None = None,
        audit_callback: AuditCallback | None = None,
    ) -> None:
        ids = [provider.provider_id for provider in providers]
        if len(ids) != len(set(ids)):
            raise ModelConfigurationError("Provider IDs must be unique")
        self._providers = tuple(providers)
        self._default_context = default_context or ModelRequestContext()
        self._audit_callback = audit_callback

    @property
    def configured_providers(self) -> tuple[str, ...]:
        """Return provider IDs only; never expose credentials or endpoint URLs."""
        return tuple(provider.provider_id for provider in self._providers)

    @property
    def default_policy(self) -> ModelDataPolicy:
        return self._default_context.data_policy

    @property
    def default_context(self) -> ModelRequestContext:
        """Return the immutable server policy used to initialise newly created cases."""
        return self._default_context

    @classmethod
    def from_env(cls) -> HybridModelGateway | None:
        """Build local/cloud OpenAI-compatible adapters from explicit environment config."""
        routes: list[ProviderRoute] = []
        timeout_default = os.getenv("OPENRESEARCH_LLM_TIMEOUT_SECONDS", "90")

        local_base = os.getenv("OPENRESEARCH_LOCAL_LLM_BASE_URL", "").strip()
        local_model = os.getenv("OPENRESEARCH_LOCAL_LLM_MODEL", "").strip()
        local_key = os.getenv("OPENRESEARCH_LOCAL_LLM_API_KEY")
        if local_base and local_model:
            timeout = _read_timeout("OPENRESEARCH_LOCAL_LLM_TIMEOUT_SECONDS", timeout_default)
            tasks = _read_tasks(
                os.getenv("OPENRESEARCH_LOCAL_LLM_TASKS", ModelTask.QUICK_CHAT.value)
            )
            routes.append(
                ProviderRoute(
                    provider_id="local",
                    kind=ProviderKind.LOCAL,
                    model=local_model,
                    adapter=OpenAICompatibleChatModel(
                        base_url=local_base,
                        model=local_model,
                        api_key=local_key,
                        timeout_seconds=timeout,
                    ),
                    tasks=tasks,
                    priority=10,
                )
            )

        cloud_base = os.getenv("OPENRESEARCH_CLOUD_LLM_BASE_URL", "").strip()
        cloud_model = os.getenv("OPENRESEARCH_CLOUD_LLM_MODEL", "").strip()
        cloud_key = os.getenv("OPENRESEARCH_CLOUD_LLM_API_KEY")
        if cloud_base and cloud_model:
            timeout = _read_timeout("OPENRESEARCH_CLOUD_LLM_TIMEOUT_SECONDS", timeout_default)
            routes.append(
                ProviderRoute(
                    provider_id="cloud",
                    kind=ProviderKind.CLOUD,
                    model=cloud_model,
                    adapter=OpenAICompatibleChatModel(
                        base_url=cloud_base,
                        model=cloud_model,
                        api_key=cloud_key,
                        timeout_seconds=timeout,
                    ),
                    tasks=frozenset(
                        {
                            ModelTask.QUICK_CHAT,
                            ModelTask.STRUCTURED_PLANNING,
                            ModelTask.EVIDENCE_SYNTHESIS,
                        }
                    ),
                    priority=20,
                )
            )

        # Backward compatibility: classify loopback endpoints as local. An unknown or
        # public legacy endpoint is treated as cloud and therefore blocked by default.
        legacy_base = os.getenv("OPENRESEARCH_LLM_BASE_URL", "").strip()
        legacy_model = os.getenv("OPENRESEARCH_LLM_MODEL", "").strip()
        if legacy_base and legacy_model and not routes:
            local = _is_loopback_endpoint(legacy_base)
            kind = ProviderKind.LOCAL if local else ProviderKind.CLOUD
            provider_id = "local" if local else "cloud"
            timeout = _read_timeout("OPENRESEARCH_LLM_TIMEOUT_SECONDS", "90")
            if local:
                tasks = _read_tasks(
                    os.getenv("OPENRESEARCH_LOCAL_LLM_TASKS", ModelTask.QUICK_CHAT.value)
                )
            else:
                tasks = frozenset(
                    {
                        ModelTask.QUICK_CHAT,
                        ModelTask.STRUCTURED_PLANNING,
                        ModelTask.EVIDENCE_SYNTHESIS,
                    }
                )
            routes.append(
                ProviderRoute(
                    provider_id=provider_id,
                    kind=kind,
                    model=legacy_model,
                    adapter=OpenAICompatibleChatModel(
                        base_url=legacy_base,
                        model=legacy_model,
                        api_key=os.getenv("OPENRESEARCH_LLM_API_KEY"),
                        timeout_seconds=timeout,
                    ),
                    tasks=tasks,
                    priority=10 if local else 20,
                )
            )

        if not routes:
            return None

        policy_raw = os.getenv(
            "OPENRESEARCH_DEFAULT_MODEL_DATA_POLICY",
            ModelDataPolicy.LOCAL_ONLY.value,
        ).strip()
        try:
            policy = ModelDataPolicy(policy_raw)
        except ValueError as exc:
            raise ModelConfigurationError(
                "OPENRESEARCH_DEFAULT_MODEL_DATA_POLICY must be local_only, "
                "hybrid_approved, or cloud_allowed"
            ) from exc

        approved = frozenset(
            item.strip()
            for item in os.getenv("OPENRESEARCH_APPROVED_CLOUD_PROVIDERS", "").split(",")
            if item.strip()
        )
        if approved and policy != ModelDataPolicy.HYBRID_APPROVED:
            raise ModelConfigurationError(
                "OPENRESEARCH_APPROVED_CLOUD_PROVIDERS may only be set when "
                "OPENRESEARCH_DEFAULT_MODEL_DATA_POLICY=hybrid_approved"
            )
        return cls(
            routes,
            default_context=ModelRequestContext(
                data_policy=policy,
                approved_cloud_providers=approved,
            ),
        )

    def _eligible(
        self,
        route: ProviderRoute,
        task: ModelTask,
        context: ModelRequestContext,
    ) -> bool:
        if task not in route.tasks:
            return False
        if route.kind == ProviderKind.LOCAL:
            return True
        if context.data_policy == ModelDataPolicy.LOCAL_ONLY:
            return False
        if context.data_policy == ModelDataPolicy.HYBRID_APPROVED:
            return route.provider_id in context.approved_cloud_providers
        return context.data_policy == ModelDataPolicy.CLOUD_ALLOWED

    def _candidates(
        self,
        task: ModelTask,
        context: ModelRequestContext,
    ) -> list[ProviderRoute]:
        eligible = [
            provider for provider in self._providers if self._eligible(provider, task, context)
        ]
        if task == ModelTask.QUICK_CHAT:
            eligible.sort(key=lambda item: (item.kind != ProviderKind.LOCAL, item.priority))
        else:
            eligible.sort(key=lambda item: (item.kind != ProviderKind.CLOUD, item.priority))
        return eligible

    async def _audit(self, event: ModelCallEvent) -> None:
        logger.info(
            "model_call provider=%s model=%s task=%s policy=%s route_reason=%s "
            "outcome=%s latency_ms=%d error_type=%s",
            event.provider_id,
            event.model,
            event.task.value,
            event.data_policy.value,
            event.route_reason,
            event.outcome,
            event.latency_ms,
            event.error_type or "",
        )
        if self._audit_callback is not None:
            result = self._audit_callback(event)
            if inspect.isawaitable(result):
                await result

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[ResponseT],
        task: ModelTask = ModelTask.STRUCTURED_PLANNING,
        context: ModelRequestContext | None = None,
    ) -> ResponseT:
        """Generate and validate structured output, retrying only policy-eligible routes."""
        active_context = context or self._default_context
        candidates = self._candidates(task, active_context)
        if not candidates:
            raise ModelGatewayError(_no_provider_message(task, active_context))
        errors: list[str] = []
        for index, route in enumerate(candidates):
            # Re-evaluate policy immediately before every attempted provider transmission.
            if not self._eligible(route, task, active_context):
                continue
            started = time.perf_counter()
            try:
                result = await route.adapter.complete_json(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    response_model=response_model,
                )
            except Exception as exc:
                elapsed = int((time.perf_counter() - started) * 1000)
                errors.append(f"{route.provider_id}: {type(exc).__name__}")
                await self._audit(
                    ModelCallEvent(
                        provider_id=route.provider_id,
                        model=route.model,
                        task=task,
                        data_policy=active_context.data_policy,
                        route_reason=_route_reason(route, active_context, index),
                        outcome="failed",
                        latency_ms=elapsed,
                        error_type=type(exc).__name__,
                    )
                )
                continue
            elapsed = int((time.perf_counter() - started) * 1000)
            await self._audit(
                ModelCallEvent(
                    provider_id=route.provider_id,
                    model=route.model,
                    task=task,
                    data_policy=active_context.data_policy,
                    route_reason=_route_reason(route, active_context, index),
                    outcome="succeeded",
                    latency_ms=elapsed,
                )
            )
            return result
        raise ModelGatewayError("All policy-eligible model providers failed: " + "; ".join(errors))

    async def complete_text(
        self,
        *,
        messages: list[dict[str, str]],
        system_prompt: str,
        task: ModelTask = ModelTask.QUICK_CHAT,
        context: ModelRequestContext | None = None,
    ) -> str:
        """Generate text, with policy re-check before each provider fallback."""
        active_context = context or self._default_context
        candidates = self._candidates(task, active_context)
        if not candidates:
            raise ModelGatewayError(_no_provider_message(task, active_context))
        errors: list[str] = []
        for index, route in enumerate(candidates):
            if not self._eligible(route, task, active_context):
                continue
            started = time.perf_counter()
            try:
                result = await route.adapter.complete_text(
                    messages=messages,
                    system_prompt=system_prompt,
                )
            except Exception as exc:
                elapsed = int((time.perf_counter() - started) * 1000)
                errors.append(f"{route.provider_id}: {type(exc).__name__}")
                await self._audit(
                    ModelCallEvent(
                        provider_id=route.provider_id,
                        model=route.model,
                        task=task,
                        data_policy=active_context.data_policy,
                        route_reason=_route_reason(route, active_context, index),
                        outcome="failed",
                        latency_ms=elapsed,
                        error_type=type(exc).__name__,
                    )
                )
                continue
            elapsed = int((time.perf_counter() - started) * 1000)
            await self._audit(
                ModelCallEvent(
                    provider_id=route.provider_id,
                    model=route.model,
                    task=task,
                    data_policy=active_context.data_policy,
                    route_reason=_route_reason(route, active_context, index),
                    outcome="succeeded",
                    latency_ms=elapsed,
                )
            )
            return result
        raise ModelGatewayError("All policy-eligible model providers failed: " + "; ".join(errors))

    async def stream_text(
        self,
        *,
        messages: list[dict[str, str]],
        system_prompt: str,
        task: ModelTask = ModelTask.QUICK_CHAT,
        context: ModelRequestContext | None = None,
    ) -> AsyncIterator[str]:
        """Stream text chunks; fallback is allowed only before any token reaches the caller."""
        active_context = context or self._default_context
        candidates = self._candidates(task, active_context)
        if not candidates:
            raise ModelGatewayError(_no_provider_message(task, active_context))
        errors: list[str] = []
        for index, route in enumerate(candidates):
            if not self._eligible(route, task, active_context):
                continue
            started = time.perf_counter()
            emitted = False
            try:
                async for chunk in route.adapter.stream_text(
                    messages=messages,
                    system_prompt=system_prompt,
                ):
                    if chunk:
                        emitted = True
                        yield chunk
            except (GeneratorExit, asyncio.CancelledError):
                elapsed = int((time.perf_counter() - started) * 1000)
                await self._audit(
                    ModelCallEvent(
                        provider_id=route.provider_id,
                        model=route.model,
                        task=task,
                        data_policy=active_context.data_policy,
                        route_reason=_route_reason(route, active_context, index),
                        outcome="cancelled",
                        latency_ms=elapsed,
                    )
                )
                raise
            except Exception as exc:
                elapsed = int((time.perf_counter() - started) * 1000)
                errors.append(f"{route.provider_id}: {type(exc).__name__}")
                await self._audit(
                    ModelCallEvent(
                        provider_id=route.provider_id,
                        model=route.model,
                        task=task,
                        data_policy=active_context.data_policy,
                        route_reason=_route_reason(route, active_context, index),
                        outcome="failed_after_output" if emitted else "failed",
                        latency_ms=elapsed,
                        error_type=type(exc).__name__,
                    )
                )
                if emitted:
                    raise ModelGatewayError(
                        "The model stream failed after output began; retry was stopped "
                        "to avoid duplicating or changing the partial answer"
                    ) from exc
                continue
            elapsed = int((time.perf_counter() - started) * 1000)
            await self._audit(
                ModelCallEvent(
                    provider_id=route.provider_id,
                    model=route.model,
                    task=task,
                    data_policy=active_context.data_policy,
                    route_reason=_route_reason(route, active_context, index),
                    outcome="succeeded",
                    latency_ms=elapsed,
                )
            )
            return
        raise ModelGatewayError("All policy-eligible model providers failed: " + "; ".join(errors))


def _read_timeout(name: str, default: str) -> float:
    raw = os.getenv(name, default).strip()
    try:
        value = float(raw)
    except ValueError as exc:
        raise ModelConfigurationError(f"{name} must be a number") from exc
    if value <= 0:
        raise ModelConfigurationError(f"{name} must be positive")
    return value


def _read_tasks(raw: str) -> frozenset[ModelTask]:
    try:
        tasks = frozenset(ModelTask(value.strip()) for value in raw.split(",") if value.strip())
    except ValueError as exc:
        allowed = ", ".join(item.value for item in ModelTask)
        raise ModelConfigurationError(f"Unknown local model task. Choose from: {allowed}") from exc
    return tasks


def _is_loopback_endpoint(base_url: str) -> bool:
    hostname = (urlparse(base_url).hostname or "").lower()
    return hostname in {"localhost", "127.0.0.1", "::1", "host.docker.internal"}


def _route_reason(route: ProviderRoute, context: ModelRequestContext, index: int) -> str:
    if route.kind == ProviderKind.LOCAL:
        return "local provider is always eligible under the current policy"
    if context.data_policy == ModelDataPolicy.HYBRID_APPROVED:
        return "provider is explicitly allowlisted for hybrid-approved data"
    if context.data_policy == ModelDataPolicy.CLOUD_ALLOWED:
        return "project policy permits cloud inference"
    return "local fallback"


def _no_provider_message(task: ModelTask, context: ModelRequestContext) -> str:
    if task == ModelTask.EMBEDDINGS:
        return (\n            "No embedding-capable provider is configured; "\n            "chat-completions adapters do not provide embeddings."\n        )
    if context.data_policy == ModelDataPolicy.LOCAL_ONLY:
        return (
            f"No local provider is configured for task '{task.value}'. Cloud providers are "
            "blocked by the local_only data policy."
        )
    if context.data_policy == ModelDataPolicy.HYBRID_APPROVED:
        return (
            f"No provider is approved for task '{task.value}'. Configure a local model or "
            "explicitly allowlist a cloud provider for this project."
        )
    return f"No configured provider supports task '{task.value}'."
