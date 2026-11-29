"""Tests for the OpenAI-compatible structured chat adapter."""

import asyncio
import json

import httpx
import pytest
from pydantic import BaseModel

from openresearch.llm.openai_compatible import (
    ModelConfigurationError,
    ModelGatewayError,
    OpenAICompatibleChatModel,
)


class ExampleResponse(BaseModel):
    answer: str


def test_adapter_posts_prompt_and_validates_structured_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://model.example/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer test-token"
        payload = json.loads(request.content)
        assert payload["model"] == "test-model"
        assert payload["response_format"] == {"type": "json_object"}
        assert payload["messages"][0]["role"] == "system"
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"answer":"validated"}'}}]},
        )

    model = OpenAICompatibleChatModel(
        base_url="https://model.example/v1",
        model="test-model",
        api_key="test-token",
        transport=httpx.MockTransport(handler),
    )
    response = asyncio.run(
        model.complete_json(
            system_prompt="Return JSON.",
            user_prompt="Answer this test.",
            response_model=ExampleResponse,
        )
    )

    assert response.answer == "validated"


def test_adapter_rejects_unstructured_model_output() -> None:
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={"choices": [{"message": {"content": "not valid JSON"}}]},
        )
    )
    model = OpenAICompatibleChatModel(
        base_url="http://model.example/v1",
        model="test-model",
        transport=transport,
    )

    with pytest.raises(ModelGatewayError, match="not valid JSON"):
        asyncio.run(
            model.complete_json(
                system_prompt="Return JSON.",
                user_prompt="Answer this test.",
                response_model=ExampleResponse,
            )
        )


def test_adapter_rejects_invalid_endpoint_configuration() -> None:
    with pytest.raises(ModelConfigurationError, match="http:// or https://"):
        OpenAICompatibleChatModel(base_url="file:///tmp/model", model="test-model")

    with pytest.raises(ModelConfigurationError, match="must not be empty"):
        OpenAICompatibleChatModel(base_url="http://model.example/v1", model=" ")


def test_adapter_streams_openai_compatible_text_deltas() -> None:
    body = (
        'data: {"choices":[{"delta":{"content":"Hello "}}]}\n\n'
        'data: {"choices":[{"delta":{"content":"world."}}]}\n\n'
        "data: [DONE]\n\n"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert payload["stream"] is True
        assert request.headers["accept"] == "text/event-stream"
        return httpx.Response(
            200,
            text=body,
            headers={"content-type": "text/event-stream"},
        )

    model = OpenAICompatibleChatModel(
        base_url="https://model.example/v1",
        model="test-model",
        transport=httpx.MockTransport(handler),
    )

    async def collect() -> list[str]:
        return [
            chunk
            async for chunk in model.stream_text(
                messages=[{"role": "user", "content": "Say hello"}],
                system_prompt="Be concise.",
            )
        ]

    assert asyncio.run(collect()) == ["Hello ", "world."]
