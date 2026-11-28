"""Validated in-process executor for trusted scientific tool adapters.

This first implementation is intentionally not a sandbox. Register only trusted,
deterministic adapters. External processes, network access, resource quotas, and
filesystem isolation must be implemented by a separate isolated runner before
untrusted or resource-intensive tools are enabled.
"""

import logging
from datetime import datetime
from time import perf_counter
from uuid import UUID, uuid4

from pydantic import ValidationError

from openresearch.contracts.base import utc_now
from openresearch.contracts.digests import canonical_json_sha256
from openresearch.contracts.scientific import (
    ApprovalDecision,
    ApprovalState,
    ArtifactRef,
    ExecutionRecord,
    ToolError,
    ToolRequest,
    ToolResult,
    ToolStatus,
)
from openresearch.tools.base import ToolExecutionContext, ToolExecutionOutput
from openresearch.tools.registry import (
    ToolNotFoundError,
    ToolRegistry,
    ToolVersionNotFoundError,
)

logger = logging.getLogger(__name__)


class ToolExecutor:
    """Run registered tools after schema, digest, and approval checks."""

    def __init__(self, registry: ToolRegistry) -> None:
        self._registry = registry

    def execute(
        self,
        request: ToolRequest,
        approval: ApprovalDecision | None = None,
    ) -> tuple[ToolResult, ExecutionRecord]:
        """Execute one request and return structured terminal records.

        Approval objects are trusted inputs from the host application's approval
        service. This class does not authenticate users or persist decisions.
        Approval must bind to both the request ID and canonical request digest.
        """
        # Deep-copy the request so later mutation of nested values cannot alter
        # the payload between digest validation and execution.
        request = request.model_copy(deep=True)
        execution_id = uuid4()
        started_at = utc_now()
        timer_started = perf_counter()
        approval_id = approval.approval_id if approval is not None else None

        try:
            request_digest = canonical_json_sha256(request)
            input_digest = canonical_json_sha256(request.inputs)
        except (TypeError, ValueError):
            return self._finish(
                request,
                execution_id,
                started_at,
                timer_started,
                ToolStatus.FAILED,
                ToolError(
                    code="INVALID_REQUEST_PAYLOAD",
                    message="Request payload cannot be represented as canonical JSON.",
                ),
                None,
                None,
                approval_id,
            )

        try:
            tool = self._registry.get(request.tool_id, request.tool_version)
        except ToolNotFoundError:
            return self._finish(
                request,
                execution_id,
                started_at,
                timer_started,
                ToolStatus.FAILED,
                ToolError(
                    code="TOOL_NOT_FOUND",
                    message="Requested tool is not registered.",
                ),
                request_digest,
                input_digest,
                approval_id,
            )
        except ToolVersionNotFoundError:
            return self._finish(
                request,
                execution_id,
                started_at,
                timer_started,
                ToolStatus.FAILED,
                ToolError(
                    code="TOOL_VERSION_UNAVAILABLE",
                    message="Requested tool version is not registered.",
                ),
                request_digest,
                input_digest,
                approval_id,
            )

        spec = tool.spec
        try:
            parsed_inputs = spec.input_model.model_validate(request.inputs)
        except ValidationError as exc:
            details = [
                {
                    "location": ".".join(str(part) for part in item["loc"]),
                    "type": item["type"],
                }
                for item in exc.errors(include_url=False)
            ]
            return self._finish(
                request,
                execution_id,
                started_at,
                timer_started,
                ToolStatus.FAILED,
                ToolError(
                    code="INVALID_TOOL_INPUT",
                    message="Tool inputs do not match the registered input schema.",
                    details={"validation_errors": details},
                ),
                request_digest,
                input_digest,
                approval_id,
            )

        if spec.requires_approval:
            if approval is None:
                return self._finish(
                    request,
                    execution_id,
                    started_at,
                    timer_started,
                    ToolStatus.DENIED,
                    ToolError(
                        code="APPROVAL_REQUIRED",
                        message="This tool requires an approval decision for this request.",
                    ),
                    request_digest,
                    input_digest,
                    approval_id,
                )
            if (
                approval.request_id != request.request_id
                or approval.request_sha256 != request_digest
            ):
                return self._finish(
                    request,
                    execution_id,
                    started_at,
                    timer_started,
                    ToolStatus.DENIED,
                    ToolError(
                        code="APPROVAL_REQUEST_MISMATCH",
                        message="Approval does not match this exact tool request.",
                    ),
                    request_digest,
                    input_digest,
                    approval_id,
                )
            if approval.expires_at is not None and approval.expires_at <= utc_now():
                return self._finish(
                    request,
                    execution_id,
                    started_at,
                    timer_started,
                    ToolStatus.DENIED,
                    ToolError(
                        code="APPROVAL_EXPIRED",
                        message="The approval for this tool request has expired.",
                    ),
                    request_digest,
                    input_digest,
                    approval_id,
                )
            if approval.state != ApprovalState.APPROVED:
                return self._finish(
                    request,
                    execution_id,
                    started_at,
                    timer_started,
                    ToolStatus.DENIED,
                    ToolError(
                        code="APPROVAL_REJECTED",
                        message="The requested tool execution was not approved.",
                    ),
                    request_digest,
                    input_digest,
                    approval_id,
                )

        context = ToolExecutionContext(
            request_id=request.request_id,
            execution_id=execution_id,
            project_id=request.project_id,
            run_id=request.run_id,
            correlation_id=request.correlation_id,
        )
        try:
            raw_output = tool.execute(parsed_inputs, context)
        except Exception:
            logger.exception(
                "Scientific tool execution failed",
                extra={
                    "tool_id": spec.tool_id,
                    "tool_version": spec.version,
                    "request_id": str(request.request_id),
                    "execution_id": str(execution_id),
                },
            )
            return self._finish(
                request,
                execution_id,
                started_at,
                timer_started,
                ToolStatus.FAILED,
                ToolError(
                    code="TOOL_EXECUTION_FAILED",
                    message="Tool execution failed. Consult protected server logs.",
                    retryable=False,
                ),
                request_digest,
                input_digest,
                approval_id,
            )

        if isinstance(raw_output, ToolExecutionOutput):
            output_data = raw_output.data
            output_artifacts = list(raw_output.artifacts)
            warnings = list(raw_output.warnings)
        else:
            output_data = raw_output
            output_artifacts = []
            warnings = []

        try:
            parsed_output = spec.output_model.model_validate(output_data)
        except ValidationError as exc:
            details = [
                {
                    "location": ".".join(str(part) for part in item["loc"]),
                    "type": item["type"],
                }
                for item in exc.errors(include_url=False)
            ]
            return self._finish(
                request,
                execution_id,
                started_at,
                timer_started,
                ToolStatus.FAILED,
                ToolError(
                    code="INVALID_TOOL_OUTPUT",
                    message="Tool output does not match its registered output schema.",
                    details={"validation_errors": details},
                ),
                request_digest,
                input_digest,
                approval_id,
                output_artifacts=output_artifacts,
                warnings=warnings,
            )

        return self._finish(
            request,
            execution_id,
            started_at,
            timer_started,
            ToolStatus.SUCCEEDED,
            None,
            request_digest,
            input_digest,
            approval_id,
            output=parsed_output.model_dump(mode="json"),
            output_schema_validated=True,
            output_artifacts=output_artifacts,
            warnings=warnings,
        )

    @staticmethod
    def _finish(
        request: ToolRequest,
        execution_id: UUID,
        started_at: datetime,
        timer_started: float,
        status: ToolStatus,
        error: ToolError | None,
        request_digest: str | None,
        input_digest: str | None,
        approval_id: UUID | None,
        *,
        output: dict | None = None,
        output_schema_validated: bool = False,
        output_artifacts: list[ArtifactRef] | None = None,
        warnings: list[str] | None = None,
    ) -> tuple[ToolResult, ExecutionRecord]:
        completed_at = utc_now()
        duration_ms = max(0, round((perf_counter() - timer_started) * 1000))
        errors = [error] if error is not None else []
        artifacts = output_artifacts or []
        result = ToolResult(
            request_id=request.request_id,
            execution_id=execution_id,
            status=status,
            output=output or {},
            output_artifacts=artifacts,
            errors=errors,
            warnings=warnings or [],
            output_schema_validated=output_schema_validated,
            started_at=started_at,
            completed_at=completed_at,
            duration_ms=duration_ms,
        )
        record = ExecutionRecord(
            execution_id=execution_id,
            request_id=request.request_id,
            project_id=request.project_id,
            run_id=request.run_id,
            tool_id=request.tool_id,
            tool_version=request.tool_version,
            status=status,
            started_at=started_at,
            completed_at=completed_at,
            duration_ms=duration_ms,
            request_sha256=request_digest,
            input_sha256=input_digest,
            input_artifact_ids=[artifact.artifact_id for artifact in request.input_artifacts],
            approval_id=approval_id,
            output_artifact_ids=[artifact.artifact_id for artifact in artifacts],
            error_codes=[item.code for item in errors],
        )
        return result, record
