"""Validated in-process executor for trusted scientific tool adapters.

This first implementation is intentionally not a sandbox. Register only trusted,
deterministic adapters. External processes, network access, resource quotas, and
filesystem isolation must be implemented by a separate isolated runner before
untrusted or resource-intensive tools are enabled.
"""

import hashlib
import json
import logging
from datetime import datetime
from time import perf_counter
from uuid import uuid4

from pydantic import ValidationError

from openresearch.contracts.base import utc_now
from openresearch.contracts.scientific import (
    ApprovalDecision,
    ApprovalState,
    ExecutionRecord,
    ToolError,
    ToolRequest,
    ToolResult,
    ToolStatus,
)
from openresearch.tools.base import ToolExecutionContext
from openresearch.tools.registry import (
    ToolNotFoundError,
    ToolRegistry,
    ToolVersionNotFoundError,
)

logger = logging.getLogger(__name__)


class ToolExecutor:
    """Run registered tools after schema and approval checks."""

    def __init__(self, registry: ToolRegistry) -> None:
        self._registry = registry

    def execute(
        self,
        request: ToolRequest,
        approval: ApprovalDecision | None = None,
    ) -> tuple[ToolResult, ExecutionRecord]:
        """Execute one tool request and always return structured terminal records.

        Approval objects are trusted inputs from the host application's approval
        service. This class does not authenticate users or persist approvals.
        """
        execution_id = uuid4()
        started_at = utc_now()
        timer_started = perf_counter()
        input_digest = self._digest_inputs(request)
        approval_id = approval.approval_id if approval is not None else None

        try:
            tool = self._registry.get(request.tool_id, request.tool_version)
        except ToolNotFoundError:
            return self._finish(
                request, execution_id, started_at, timer_started,
                ToolStatus.FAILED, ToolError(
                    code="TOOL_NOT_FOUND", message="Requested tool is not registered."
                ), input_digest, approval_id,
            )
        except ToolVersionNotFoundError:
            return self._finish(
                request, execution_id, started_at, timer_started,
                ToolStatus.FAILED, ToolError(
                    code="TOOL_VERSION_UNAVAILABLE",
                    message="Requested tool version is not registered.",
                ), input_digest, approval_id,
            )

        spec = tool.spec
        if spec.requires_approval:
            if approval is None or approval.request_id != request.request_id:
                return self._finish(
                    request, execution_id, started_at, timer_started,
                    ToolStatus.DENIED, ToolError(
                        code="APPROVAL_REQUIRED",
                        message="This tool requires an approval decision for this request.",
                    ), input_digest, approval_id,
                )
            if approval.state != ApprovalState.APPROVED:
                return self._finish(
                    request, execution_id, started_at, timer_started,
                    ToolStatus.DENIED, ToolError(
                        code="APPROVAL_REJECTED",
                        message="The requested tool execution was not approved.",
                    ), input_digest, approval_id,
                )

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
                request, execution_id, started_at, timer_started,
                ToolStatus.FAILED, ToolError(
                    code="INVALID_TOOL_INPUT",
                    message="Tool inputs do not match the registered input schema.",
                    details={"validation_errors": details},
                ), input_digest, approval_id,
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
                request, execution_id, started_at, timer_started,
                ToolStatus.FAILED, ToolError(
                    code="TOOL_EXECUTION_FAILED",
                    message="Tool execution failed. Consult protected server logs.",
                    retryable=False,
                ), input_digest, approval_id,
            )

        try:
            parsed_output = spec.output_model.model_validate(raw_output)
        except ValidationError as exc:
            details = [
                {
                    "location": ".".join(str(part) for part in item["loc"]),
                    "type": item["type"],
                }
                for item in exc.errors(include_url=False)
            ]
            return self._finish(
                request, execution_id, started_at, timer_started,
                ToolStatus.FAILED, ToolError(
                    code="INVALID_TOOL_OUTPUT",
                    message="Tool output does not match its registered output schema.",
                    details={"validation_errors": details},
                ), input_digest, approval_id,
            )

        return self._finish(
            request,
            execution_id,
            started_at,
            timer_started,
            ToolStatus.SUCCEEDED,
            None,
            input_digest,
            approval_id,
            output=parsed_output.model_dump(mode="json"),
            output_schema_validated=True,
        )

    @staticmethod
    def _digest_inputs(request: ToolRequest) -> str | None:
        try:
            canonical = json.dumps(
                request.inputs,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
                allow_nan=False,
            ).encode("utf-8")
        except (TypeError, ValueError):
            return None
        return hashlib.sha256(canonical).hexdigest()

    @staticmethod
    def _finish(
        request: ToolRequest,
        execution_id,
        started_at: datetime,
        timer_started: float,
        status: ToolStatus,
        error: ToolError | None,
        input_digest: str | None,
        approval_id,
        *,
        output: dict | None = None,
        output_schema_validated: bool = False,
    ) -> tuple[ToolResult, ExecutionRecord]:
        completed_at = utc_now()
        duration_ms = max(0, round((perf_counter() - timer_started) * 1000))
        errors = [error] if error is not None else []
        result = ToolResult(
            request_id=request.request_id,
            execution_id=execution_id,
            status=status,
            output=output or {},
            errors=errors,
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
            input_sha256=input_digest,
            approval_id=approval_id,
            error_codes=[item.code for item in errors],
        )
        return result, record
