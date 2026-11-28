from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from openresearch.contracts.base import StrictContract
from openresearch.contracts.digests import canonical_json_sha256
from openresearch.contracts.scientific import (
    ApprovalDecision,
    ApprovalState,
    ArtifactProvenance,
    ArtifactRef,
    ToolRequest,
    ToolStatus,
)
from openresearch.tools.base import (
    ScientificTool,
    ToolExecutionContext,
    ToolExecutionOutput,
    ToolSpec,
)
from openresearch.tools.executor import ToolExecutor
from openresearch.tools.registry import ToolRegistry


class ExampleInput(StrictContract):
    value: int


class ExampleOutput(StrictContract):
    doubled: int


class ExampleTool(
    ScientificTool[ExampleInput, ExampleOutput]
):
    def __init__(
        self,
        *,
        requires_approval: bool = False,
        invalid_output: bool = False,
        raises: bool = False,
        emit_artifact: bool = False,
    ) -> None:
        self.invalid_output = invalid_output
        self.raises = raises
        self.emit_artifact = emit_artifact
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
    ) -> ExampleOutput | ToolExecutionOutput[ExampleOutput]:
        del context
        if self.raises:
            raise RuntimeError("sensitive internal exception details")
        if self.invalid_output:
            return {"wrong": "shape"}  # type: ignore[return-value]
        output = ExampleOutput(doubled=inputs.value * 2)
        if self.emit_artifact:
            artifact = ArtifactRef(
                artifact_id="output-1",
                uri="artifact://project-1/result.json",
                sha256="b" * 64,
                created_at=datetime.now(UTC),
                provenance=ArtifactProvenance(
                    producer_tool_id="test.math.double",
                    producer_tool_version="1.0.0",
                ),
            )
            return ToolExecutionOutput(
                data=output,
                artifacts=(artifact,),
                warnings=("This is an integration-test warning",),
            )
        return output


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


def make_approval(request: ToolRequest, **overrides) -> ApprovalDecision:
    return ApprovalDecision(
        request_id=request.request_id,
        request_sha256=canonical_json_sha256(request),
        state=ApprovalState.APPROVED,
        decided_by="researcher-1",
        **overrides,
    )


def test_executor_returns_typed_success_and_provenance_record() -> None:
    request = make_request()
    result, record = make_executor(ExampleTool()).execute(request)

    assert result.status == ToolStatus.SUCCEEDED
    assert result.output == {"doubled": 8}
    assert result.output_schema_validated is True
    assert result.request_id == request.request_id
    assert record.request_id == request.request_id
    assert record.input_sha256 == canonical_json_sha256(request.inputs)
    assert record.request_sha256 == canonical_json_sha256(request)
    assert len(record.input_sha256) == 64
    assert record.input_artifact_ids == []


def test_executor_propagates_output_artifacts_and_warnings() -> None:
    result, record = make_executor(ExampleTool(emit_artifact=True)).execute(make_request())

    assert result.status == ToolStatus.SUCCEEDED
    assert result.output == {"doubled": 8}
    assert result.output_artifacts[0].artifact_id == "output-1"
    assert result.warnings == ["This is an integration-test warning"]
    assert record.output_artifact_ids == ["output-1"]


def test_executor_rejects_strict_input_type_mismatch() -> None:
    result, record = make_executor(ExampleTool()).execute(
        make_request({"value": "4"})
    )

    assert result.status == ToolStatus.FAILED
    assert result.errors[0].code == "INVALID_TOOL_INPUT"
    assert record.error_codes == ["INVALID_TOOL_INPUT"]


def test_executor_rejects_non_finite_json_number_before_execution() -> None:
    result, record = make_executor(ExampleTool()).execute(
        make_request({"value": float("nan")})
    )

    assert result.status == ToolStatus.FAILED
    assert result.errors[0].code == "INVALID_REQUEST_PAYLOAD"
    assert record.request_sha256 is None


def test_executor_enforces_request_bound_approval() -> None:
    request = make_request()
    executor = make_executor(ExampleTool(requires_approval=True))

    denied, _ = executor.execute(request)
    assert denied.status == ToolStatus.DENIED
    assert denied.errors[0].code == "APPROVAL_REQUIRED"

    wrong_request_approval = ApprovalDecision(
        request_id=uuid4(),
        request_sha256="0" * 64,
        state=ApprovalState.APPROVED,
        decided_by="researcher-1",
    )
    denied_mismatch, _ = executor.execute(request, wrong_request_approval)
    assert denied_mismatch.status == ToolStatus.DENIED
    assert denied_mismatch.errors[0].code == "APPROVAL_REQUEST_MISMATCH"

    approval = make_approval(request)
    succeeded, record = executor.execute(request, approval)
    assert succeeded.status == ToolStatus.SUCCEEDED
    assert record.approval_id == approval.approval_id


def test_approval_cannot_be_replayed_for_modified_payload() -> None:
    request = make_request()
    approval = make_approval(request)
    modified_request = request.model_copy(update={"inputs": {"value": 100}})

    result, _ = make_executor(ExampleTool(requires_approval=True)).execute(
        modified_request, approval
    )

    assert result.status == ToolStatus.DENIED
    assert result.errors[0].code == "APPROVAL_REQUEST_MISMATCH"


def test_executor_rejects_expired_approval() -> None:
    request = make_request()
    now = datetime.now(UTC)
    approval = make_approval(
        request,
        created_at=now - timedelta(hours=2),
        expires_at=now - timedelta(hours=1),
    )

    result, _ = make_executor(ExampleTool(requires_approval=True)).execute(
        request, approval
    )

    assert result.status == ToolStatus.DENIED
    assert result.errors[0].code == "APPROVAL_EXPIRED"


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


def test_tool_execution_output_requires_checksummed_artifacts() -> None:
    artifact = ArtifactRef(
        artifact_id="missing-checksum",
        uri="artifact://project-1/output.bin",
        created_at=datetime.now(UTC),
    )
    with pytest.raises(ValueError, match="SHA-256 checksum"):
        ToolExecutionOutput(
            data=ExampleOutput(doubled=8),
            artifacts=(artifact,),
        )
