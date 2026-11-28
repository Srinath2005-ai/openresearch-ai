"""Base interfaces for registered scientific tools."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Generic, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

InputModel = TypeVar("InputModel", bound=BaseModel)
OutputModel = TypeVar("OutputModel", bound=BaseModel)


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """Immutable metadata and schemas for one versioned scientific tool."""

    tool_id: str
    version: str
    name: str
    description: str
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    requires_approval: bool = False

    def __post_init__(self) -> None:
        import re

        if not re.fullmatch(r"[a-z][a-z0-9_.-]{2,199}", self.tool_id):
            raise ValueError("tool_id must be a lowercase dotted/sluggable identifier")
        if not re.fullmatch(r"\d+\.\d+\.\d+", self.version):
            raise ValueError("tool version must use MAJOR.MINOR.PATCH")
        if not self.name.strip() or not self.description.strip():
            raise ValueError("tool name and description must not be empty")
        if not issubclass(self.input_model, BaseModel):
            raise TypeError("input_model must be a Pydantic BaseModel class")
        if not issubclass(self.output_model, BaseModel):
            raise TypeError("output_model must be a Pydantic BaseModel class")


class ToolExecutionContext(BaseModel):
    """Non-secret execution context provided to a tool adapter."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    request_id: UUID
    execution_id: UUID
    project_id: str = Field(min_length=1, max_length=200)
    run_id: str = Field(min_length=1, max_length=200)
    correlation_id: UUID


class ScientificTool(ABC, Generic[InputModel, OutputModel]):
    """Interface implemented by every registered scientific tool."""

    @property
    @abstractmethod
    def spec(self) -> ToolSpec:
        """Return immutable tool metadata and input/output schemas."""

    @abstractmethod
    def execute(
        self,
        inputs: InputModel,
        context: ToolExecutionContext,
    ) -> OutputModel:
        """Execute the tool and return a Pydantic output model."""
