import pytest

from openresearch.contracts.base import StrictContract
from openresearch.tools.base import ScientificTool, ToolExecutionContext, ToolSpec
from openresearch.tools.registry import (
    DuplicateToolError,
    ToolNotFoundError,
    ToolRegistry,
    ToolVersionNotFoundError,
)


class ExampleInput(StrictContract):
    value: int


class ExampleOutput(StrictContract):
    doubled: int


class ExampleTool(ScientificTool[ExampleInput, ExampleOutput]):
    def __init__(self, version: str = "1.0.0") -> None:
        self._spec = ToolSpec(
            tool_id="test.math.double",
            version=version,
            name="Double a number",
            description="A deterministic registry test tool.",
            input_model=ExampleInput,
            output_model=ExampleOutput,
        )

    @property
    def spec(self) -> ToolSpec:
        return self._spec

    def execute(
        self,
        inputs: ExampleInput,
        context: ToolExecutionContext,
    ) -> ExampleOutput:
        del context
        return ExampleOutput(doubled=inputs.value * 2)


def test_registry_registers_and_resolves_exact_version() -> None:
    registry = ToolRegistry()
    tool = ExampleTool()
    registry.register(tool)

    assert registry.get("test.math.double", "1.0.0") is tool
    assert len(registry) == 1
    assert registry.list_specs() == (tool.spec,)


def test_registry_rejects_duplicate_id_and_version() -> None:
    registry = ToolRegistry()
    registry.register(ExampleTool())
    with pytest.raises(DuplicateToolError):
        registry.register(ExampleTool())


def test_registry_distinguishes_unknown_tool_and_version() -> None:
    registry = ToolRegistry()
    registry.register(ExampleTool())

    with pytest.raises(ToolNotFoundError):
        registry.get("unknown.tool", "1.0.0")
    with pytest.raises(ToolVersionNotFoundError):
        registry.get("test.math.double", "2.0.0")
