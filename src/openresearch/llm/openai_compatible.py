"""OpenAI-compatible chat completions adapter.

This adapter is intentionally limited to text generation. It does not expose
provider tool-calling, shell execution, or arbitrary function execution.
"""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

ResponseT = TypeVar("ResponseT", bound=BaseModel)


class ModelConfigurationError(ValueError):
    """Raised when the model endpoint configuration is invalid."""


class ModelGatewayError(RuntimeError):
    """Raised when a model request fails or returns invalid structured output."""


class OpenAICompatibleChatModel:
    """Minimal adapter for an OpenAI-compatible chat completions endpoint."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout_seconds: float = 90.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        normalized_url = base_url.strip().rstrip("/")
        if not normalized_url.startswith(("http://", "https://")):
            raise ModelConfigurationError("base_url must be an http:// or https:// URL")
        if not model.strip():
            raise ModelConfigurationError("model must not be empty")
        if timeout_seconds <= 0:
            raise ModelConfigurationError("timeout_seconds must be positive")

        self._endpoint = f"{normalized_url}/chat/completions"
        self._model = model.strip()
        self._api_key = api_key.strip() if api_key and api_key.strip() else None
        self._timeout_seconds = timeout_seconds
        self._transport = transport

    @classmethod
    def from_env(cls) -> OpenAICompatibleChatModel | None:
        """Build the adapter from environment variables, or return None if unset."""
        base_url = os.getenv("OPENRESEARCH_LLM_BASE_URL", "").strip()
        model = os.getenv("OPENRESEARCH_LLM_MODEL", "").strip()
        if not base_url or not model:
            return None

        timeout_raw = os.getenv("OPENRESEARCH_LLM_TIMEOUT_SECONDS", "90").strip()
        try:
            timeout_seconds = float(timeout_raw)
        except ValueError as exc:
            raise ModelConfigurationError(
                "OPENRESEARCH_LLM_TIMEOUT_SECONDS must be a number"
            ) from exc

        return cls(
            base_url=base_url,
            model=model,
            api_key=os.getenv("OPENRESEARCH_LLM_API_KEY"),
            timeout_seconds=timeout_seconds,
        )

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[ResponseT],
    ) -> ResponseT:
        """Request JSON text and validate it against the requested response model."""
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
        }

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(
                    self._endpoint,
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
                response_payload = response.json()
        except httpx.TimeoutException as exc:
            raise ModelGatewayError("The configured model endpoint timed out") from exc
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            raise ModelGatewayError(
                f"The configured model endpoint returned HTTP {status_code}"
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise ModelGatewayError("Could not communicate with the model endpoint") from exc

        try:
            content = response_payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelGatewayError(
                "The model endpoint returned an unexpected chat-completions response"
            ) from exc

        if not isinstance(content, str) or not content.strip():
            raise ModelGatewayError("The model endpoint returned an empty response")

        try:
            return response_model.model_validate_json(content)
        except (ValidationError, ValueError) as exc:
            raise ModelGatewayError(
                "The model response was not valid JSON for the required research schema"
            ) from exc

    async def stream_text(
        self,
        *,
        messages: list[dict[str, str]],
        system_prompt: str,
    ) -> AsyncIterator[str]:
        """Stream text deltas from an OpenAI-compatible SSE chat endpoint."""
        safe_messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for message in messages[-20:]:
            role = message.get("role")
            text = message.get("content")
            if role not in {"user", "assistant"}:
                continue
            if not isinstance(text, str) or not text.strip():
                continue
            safe_messages.append({"role": role, "content": text[:12_000]})
        if len(safe_messages) == 1:
            raise ValueError("At least one user or assistant message is required")

        headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        payload = {
            "model": self._model,
            "messages": safe_messages,
            "temperature": 0.2,
            "stream": True,
        }
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                async with client.stream(
                    "POST",
                    self._endpoint,
                    headers=headers,
                    json=payload,
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        if not data:
                            continue
                        try:
                            event = json.loads(data)
                        except ValueError as exc:
                            raise ModelGatewayError(
                                "The model endpoint returned malformed streaming data"
                            ) from exc
                        try:
                            delta = event["choices"][0].get("delta", {}).get("content")
                        except (KeyError, IndexError, TypeError) as exc:
                            raise ModelGatewayError(
                                "The model endpoint returned an unexpected streaming response"
                            ) from exc
                        if delta is None:
                            continue
                        if not isinstance(delta, str):
                            raise ModelGatewayError(
                                "The model endpoint returned a non-text streaming delta"
                            )
                        if delta:
                            yield delta
        except httpx.TimeoutException as exc:
            raise ModelGatewayError("The configured model endpoint timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise ModelGatewayError(
                f"The configured model endpoint returned HTTP {exc.response.status_code}"
            ) from exc
        except httpx.HTTPError as exc:
            raise ModelGatewayError("Could not communicate with the model endpoint") from exc

    async def complete_text(
        self,
        *,
        messages: list[dict[str, str]],
        system_prompt: str,
    ) -> str:
        """Generate a plain-text conversational response from bounded role/content messages."""
        safe_messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for message in messages[-20:]:
            role = message.get("role")
            content = message.get("content")
            if role not in {"user", "assistant"}:
                continue
            if not isinstance(content, str) or not content.strip():
                continue
            safe_messages.append({"role": role, "content": content[:12_000]})

        if len(safe_messages) == 1:
            raise ValueError("At least one user or assistant message is required")

        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        payload = {
            "model": self._model,
            "messages": safe_messages,
            "temperature": 0.2,
        }
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(
                    self._endpoint,
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
                response_payload = response.json()
        except httpx.TimeoutException as exc:
            raise ModelGatewayError("The configured model endpoint timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise ModelGatewayError(
                f"The configured model endpoint returned HTTP {exc.response.status_code}"
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise ModelGatewayError("Could not communicate with the model endpoint") from exc

        try:
            content = response_payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelGatewayError(
                "The model endpoint returned an unexpected chat-completions response"
            ) from exc
        if not isinstance(content, str) or not content.strip():
            raise ModelGatewayError("The model endpoint returned an empty response")
        return content.strip()
