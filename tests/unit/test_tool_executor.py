from uuid import uuid4

from openresearch.contracts.base import StrictContract
from openresearch.contracts.scientific import (
    ApprovalDecision,
    ApprovalState,
    ToolRequest,
    ToolStatus,
)
from openresearch.tools.base import ScientificTool, ToolExecutionContext, ToolSpec
from openresearch.tools.executor import ToolExecutor
from openresearch.tools.registry import ToolRegistry


class ExampleInput(StrictContract):
    value: int


class ExampleOutput(StrictContract):
    doubled: int


class ExampleTool(ScientificTool[ExampleInput, ExampleOutput]):
    def __init__(
        self,
        *,
        requires_approval: bool = False,
        invalid_output: bool = False,
        raises: bool = False,
    ) -> None:
        self.invalid_output = invalid_output
        self.raises = raises
        self._spec = ToolSpec(
            tool_id="test.math.double",
            version="1.0.0",
            name="Double a number",
            description="A deterministic executor test tool.",
            input_model=ExampleInput,
            output_model=ExampleOutput,
            requires_approval=requires_approval,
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
        if self.raises:
            raise RuntimeError("sensitive internal exception details")
        if self.invalid_output:
            return {"wrong": "shape"}  # type: ignore[return-value]
        return ExampleOutput(doubled=inputs.value * 2)


def make_request(inputs: dict | None = None) -> ToolRequest:
    return ToolRequest(
        project_id="project-1",
        run_id="run-1",
        tool_id="test.math.double",
        tool_version="1.0.0",
        inputs=inputs if inputs is not None else {"value": 4},
    )


def make_executor(tool: ExampleTool) -> ToolExecutor:
    registry = ToolRegistry()
    registry.register(tool)
    return ToolExecutor(registry)


def test_executor_returns_typed_success_and_provenance_record() -> None:
    request = make_request()
    result, record = make_executor(ExampleTool()).execute(request)

    assert result.status == ToolStatus.SUCCEEDED
    assert result.output == {"doubled": 8}
    assert result.output_schema_validated is True
    assert result.request_id == request.request_id
    assert record.request_id == request.request_id
    assert record.input_sha256 is not None
    assert len(record.input_sha256) == 64


def test_executor_rejects_strict_input_type_mismatch() -> None:
    result, record = make_executor(ExampleTool()).execute(
        make_request({"value": "4"})
    )

    assert result.status == ToolStatus.FAILED
    assert result.errors[0].code == "INVALID_TOOL_INPUT"
    assert record.error_codes == ["INVALID_TOOL_INPUT"]


def test_executor_enforces_approval_for_protected_tool() -> None:
    tool = ExampleTool(requires_approval=True)
    request = make_request()
    executor = make_executor(tool)

    denied, _ = executor.execute(request)
    assert denied.status == ToolStatus.DENIED
    assert denied.errors[0].code == "APPROVAL_REQUIRED"

    wrong_request_approval = ApprovalDecision(
        request_id=uuid4(),
        state=ApprovalState.APPROVED,
        decided_by="researcher-1",
    )
    denied_mismatch, _ = executor.execute(request, wrong_request_approval)
    assert denied_mismatch.status == ToolStatus.DENIED

    approval = ApprovalDecision(
        request_id=request.request_id,
        state=ApprovalState.APPROVED,
        decided_by="researcher-1",
    )
    succeeded, record = executor.execute(request, approval)
    assert succeeded.status == ToolStatus.SUCCEEDED
    assert record.approval_id == approval.approval_id


def test_executor_rejects_invalid_tool_output() -> None:
    result, _ = make_executor(ExampleTool(invalid_output=True)).execute(make_request())

    assert result.status == ToolStatus.FAILED
    assert result.errors[0].code == "INVALID_TOOL_OUTPUT"


def test_executor_does_not_expose_internal_exception_message() -> None:
    result, _ = make_executor(ExampleTool(raises=True)).execute(make_request())

    assert result.status == ToolStatus.FAILED
    assert result.errors[0].code == "TOOL_EXECUTION_FAILED"
    assert "sensitive internal" not in result.errors[0].message


def test_executor_reports_unregistered_tool() -> None:
    registry = ToolRegistry()
    result, _ = ToolExecutor(registry).execute(make_request())

    assert result.status == ToolStatus.FAILED
    assert result.errors[0].code == "TOOL_NOT_FOUND"
