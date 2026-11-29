"""Policy, routing, fallback, and streaming tests for the hybrid model gateway."""

import asyncio
from collections.abc import AsyncIterator
from typing import TypeVar

import pytest
from pydantic import BaseModel

from openresearch.llm.gateway import (
    HybridModelGateway,
    ModelCallEvent,
    ModelDataPolicy,
    ModelRequestContext,
    ModelTask,
    ProviderKind,
    ProviderRoute,
)
from openresearch.llm.openai_compatible import ModelConfigurationError, ModelGatewayError

ResponseT = TypeVar("ResponseT", bound=BaseModel)


class OutputModel(BaseModel):
    answer: str


class FakeProvider:
    def __init__(self, *, text: str = "answer", fail: bool = False, chunks=None):
        self.text = text
        self.fail = fail
        self.chunks = chunks or [text]
        self.calls = 0

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[ResponseT],
    ) -> ResponseT:
        self.calls += 1
        if self.fail:
            raise ModelGatewayError("provider unavailable")
        return response_model.model_validate({"answer": self.text})

    async def complete_text(
        self,
        *,
        messages: list[dict[str, str]],
        system_prompt: str,
    ) -> str:
        self.calls += 1
        if self.fail:
            raise ModelGatewayError("provider unavailable")
        return self.text

    async def stream_text(
        self,
        *,
        messages: list[dict[str, str]],
        system_prompt: str,
    ) -> AsyncIterator[str]:
        self.calls += 1
        if self.fail:
            raise ModelGatewayError("provider unavailable")
        for chunk in self.chunks:
            yield chunk


def route(provider_id, kind, provider, tasks=None, priority=100):
    return ProviderRoute(
        provider_id=provider_id,
        kind=kind,
        model=f"{provider_id}-model",
        adapter=provider,
        tasks=frozenset(tasks or {ModelTask.QUICK_CHAT}),
        priority=priority,
    )


def test_local_only_policy_blocks_cloud_provider():
    local = FakeProvider(text="local answer")
    cloud = FakeProvider(text="cloud answer")
    gateway = HybridModelGateway(
        [
            route("cloud", ProviderKind.CLOUD, cloud),
            route("local", ProviderKind.LOCAL, local),
        ]
    )

    result = asyncio.run(
        gateway.complete_text(
            messages=[{"role": "user", "content": "Hello"}],
            system_prompt="",
        )
    )

    assert result == "local answer"
    assert local.calls == 1
    assert cloud.calls == 0


def test_local_only_policy_prevents_cloud_fallback_after_local_failure():
    local = FakeProvider(fail=True)
    cloud = FakeProvider(text="must not receive private prompt")
    gateway = HybridModelGateway(
        [
            route("local", ProviderKind.LOCAL, local),
            route("cloud", ProviderKind.CLOUD, cloud),
        ]
    )

    with pytest.raises(ModelGatewayError, match="All policy-eligible"):
        asyncio.run(
            gateway.complete_text(
                messages=[{"role": "user", "content": "private research"}],
                system_prompt="",
            )
        )

    assert local.calls == 1
    assert cloud.calls == 0


def test_hybrid_approved_policy_requires_exact_cloud_allowlist():
    cloud = FakeProvider(text="approved")
    provider = route("cloud-eu", ProviderKind.CLOUD, cloud)
    gateway = HybridModelGateway([provider])
    messages = [{"role": "user", "content": "approved content"}]

    with pytest.raises(ModelGatewayError, match="No provider is approved"):
        asyncio.run(
            gateway.complete_text(
                messages=messages,
                system_prompt="",
                context=ModelRequestContext(data_policy=ModelDataPolicy.HYBRID_APPROVED),
            )
        )
    assert cloud.calls == 0

    result = asyncio.run(
        gateway.complete_text(
            messages=messages,
            system_prompt="",
            context=ModelRequestContext(
                data_policy=ModelDataPolicy.HYBRID_APPROVED,
                approved_cloud_providers=frozenset({"cloud-eu"}),
            ),
        )
    )
    assert result == "approved"
    assert cloud.calls == 1


def test_cloud_allowed_prefers_cloud_for_structured_planning():
    local = FakeProvider(text="local plan")
    cloud = FakeProvider(text="cloud plan")
    gateway = HybridModelGateway(
        [
            route(
                "local",
                ProviderKind.LOCAL,
                local,
                tasks={ModelTask.STRUCTURED_PLANNING},
            ),
            route(
                "cloud",
                ProviderKind.CLOUD,
                cloud,
                tasks={ModelTask.STRUCTURED_PLANNING},
            ),
        ],
        default_context=ModelRequestContext(data_policy=ModelDataPolicy.CLOUD_ALLOWED),
    )

    result = asyncio.run(
        gateway.complete_json(
            system_prompt="",
            user_prompt="plan",
            response_model=OutputModel,
        )
    )

    assert result.answer == "cloud plan"
    assert cloud.calls == 1
    assert local.calls == 0


def test_local_provider_is_not_assumed_capable_of_planning():
    local = FakeProvider(text="weak plan")
    gateway = HybridModelGateway(
        [route("local", ProviderKind.LOCAL, local, tasks={ModelTask.QUICK_CHAT})]
    )

    with pytest.raises(ModelGatewayError, match="No local provider is configured for task"):
        asyncio.run(
            gateway.complete_json(
                system_prompt="",
                user_prompt="plan",
                response_model=OutputModel,
            )
        )
    assert local.calls == 0


def test_gateway_emits_provider_policy_and_latency_audit():
    events: list[ModelCallEvent] = []
    provider = FakeProvider(text="hello")
    gateway = HybridModelGateway(
        [route("local", ProviderKind.LOCAL, provider)],
        audit_callback=events.append,
    )

    result = asyncio.run(
        gateway.complete_text(messages=[{"role": "user", "content": "hi"}], system_prompt="")
    )

    assert result == "hello"
    assert len(events) == 1
    assert events[0].provider_id == "local"
    assert events[0].model == "local-model"
    assert events[0].task == ModelTask.QUICK_CHAT
    assert events[0].data_policy == ModelDataPolicy.LOCAL_ONLY
    assert events[0].outcome == "succeeded"
    assert events[0].latency_ms >= 0


def test_streaming_uses_only_policy_eligible_provider():
    local = FakeProvider(chunks=["first ", "second"])
    cloud = FakeProvider(chunks=["private cloud answer"])
    gateway = HybridModelGateway(
        [
            route("cloud", ProviderKind.CLOUD, cloud),
            route("local", ProviderKind.LOCAL, local),
        ]
    )

    async def collect():
        return [
            chunk
            async for chunk in gateway.stream_text(
                messages=[{"role": "user", "content": "hello"}],
                system_prompt="",
            )
        ]

    assert asyncio.run(collect()) == ["first ", "second"]
    assert local.calls == 1
    assert cloud.calls == 0


def test_gateway_exposes_only_provider_ids():
    provider = FakeProvider()
    gateway = HybridModelGateway([route("local", ProviderKind.LOCAL, provider)])

    assert gateway.configured_providers == ("local",)
    assert gateway.default_policy == ModelDataPolicy.LOCAL_ONLY


def test_stream_cancellation_is_audited_and_does_not_switch_provider():
    events: list[ModelCallEvent] = []
    local = FakeProvider(chunks=["first", "second"])
    cloud = FakeProvider(chunks=["different answer"])
    gateway = HybridModelGateway(
        [
            route("local", ProviderKind.LOCAL, local),
            route("cloud", ProviderKind.CLOUD, cloud),
        ],
        default_context=ModelRequestContext(data_policy=ModelDataPolicy.CLOUD_ALLOWED),
        audit_callback=events.append,
    )

    async def cancel_after_first_chunk():
        stream = gateway.stream_text(
            messages=[{"role": "user", "content": "hello"}],
            system_prompt="",
        )
        first = await anext(stream)
        await stream.aclose()
        return first

    assert asyncio.run(cancel_after_first_chunk()) == "first"
    assert local.calls == 1
    assert cloud.calls == 0
    assert len(events) == 1
    assert events[0].outcome == "cancelled"


def test_from_env_rejects_cloud_allowlist_outside_hybrid_policy(monkeypatch):
    for name in (
        "OPENRESEARCH_LOCAL_LLM_BASE_URL",
        "OPENRESEARCH_LOCAL_LLM_MODEL",
        "OPENRESEARCH_LOCAL_LLM_API_KEY",
        "OPENRESEARCH_LOCAL_LLM_TIMEOUT_SECONDS",
        "OPENRESEARCH_LOCAL_LLM_TASKS",
        "OPENRESEARCH_LLM_BASE_URL",
        "OPENRESEARCH_LLM_MODEL",
        "OPENRESEARCH_LLM_API_KEY",
        "OPENRESEARCH_LLM_TIMEOUT_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OPENRESEARCH_CLOUD_LLM_BASE_URL", "https://cloud.example/v1")
    monkeypatch.setenv("OPENRESEARCH_CLOUD_LLM_MODEL", "test-model")
    monkeypatch.setenv("OPENRESEARCH_DEFAULT_MODEL_DATA_POLICY", "cloud_allowed")
    monkeypatch.setenv("OPENRESEARCH_APPROVED_CLOUD_PROVIDERS", "cloud")

    with pytest.raises(ModelConfigurationError, match="only be set"):
        HybridModelGateway.from_env()
