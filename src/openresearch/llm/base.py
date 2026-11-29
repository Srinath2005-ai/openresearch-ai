"""Provider-neutral model interfaces."""

from collections.abc import AsyncIterator
from typing import Protocol, TypeVar

from pydantic import BaseModel

ResponseT = TypeVar("ResponseT", bound=BaseModel)


class StructuredChatModel(Protocol):
    """A chat model that returns data validated against a Pydantic model."""

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[ResponseT],
    ) -> ResponseT:
        """Generate and validate one structured response."""
        ...


class ConversationalChatModel(Protocol):
    """A text model that supports complete and streaming conversational replies."""

    async def complete_text(
        self,
        *,
        messages: list[dict[str, str]],
        system_prompt: str,
    ) -> str:
        """Generate one complete conversational response."""
        ...

    def stream_text(
        self,
        *,
        messages: list[dict[str, str]],
        system_prompt: str,
    ) -> AsyncIterator[str]:
        """Yield text deltas as the provider generates them."""
        ...
