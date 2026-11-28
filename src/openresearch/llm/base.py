"""Provider-neutral structured chat model interface."""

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
