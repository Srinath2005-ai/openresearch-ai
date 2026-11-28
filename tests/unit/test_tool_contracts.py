from datetime import datetime, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from openresearch.contracts.scientific import (
    ArtifactProvenance,
    ArtifactRef,
    ToolError,
    ToolRequest,
    ToolResult,
    ToolStatus,
)


def test_tool_request_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        ToolRequest(
            project_id="project-1",
            run_id="run-1",
            tool_id="protein.sequence.composition",
            tool_version="0.1.0",
            inputs={"sequence": "ACD"},
            unapproved_side_effect=True,
        )


def test_tool_request_rejects_non_semver_tool_version() -> None:
    with pytest.raises(ValidationError):
        ToolRequest(
            project_id="project-1",
            run_id="run-1",
            tool_id="protein.sequence.composition",
            tool_version="latest",
            inputs={"sequence": "ACD"},
        )


def test_tool_request_accepts_nested_json_values() -> None:
    request = ToolRequest(
        project_id="project-1",
        run_id="run-1",
        tool_id="protein.sequence.composition",
        tool_version="0.1.0",
        inputs={"sequence": "ACD", "options": {"include": ["counts", "mass"]}},
    )
    assert request.inputs["options"]["include"] == ["counts", "mass"]


def test_artifact_ref_validates_checksum_uri_and_provenance() -> None:
    provenance = ArtifactProvenance(
        source_name="Example dataset",
        source_uri="https://example.org/dataset",
        source_version="release-1",
        license="CC-BY-4.0",
        retrieved_at=datetime.now(timezone.utc),
    )
    artifact = ArtifactRef(
        artifact_id="artifact-1",
        uri="artifact://project-1/protein.pdb",
        sha256="a" * 64,
        created_at=datetime.now(timezone.utc),
        provenance=provenance,
    )
    assert artifact.sha256 == "a" * 64
    assert artifact.provenance.source_name == "Example dataset"

    with pytest.raises(ValidationError):
        ArtifactRef(
            artifact_id="artifact-2",
            uri="file with spaces.pdb",
            sha256="not-a-checksum",
            created_at=datetime.now(timezone.utc),
        )


def test_artifact_producer_id_requires_version() -> None:
    with pytest.raises(ValidationError):
        ArtifactProvenance(producer_tool_id="protein.sequence.composition")


def test_success_result_requires_schema_validated_output() -> None:
    with pytest.raises(ValidationError):
        ToolResult(
            request_id=uuid4(),
            execution_id=uuid4(),
            status=ToolStatus.SUCCEEDED,
            started_at=datetime.now(timezone.utc),
            completed_at=datetime.now(timezone.utc),
            duration_ms=1,
            output_schema_validated=False,
        )


def test_failed_result_requires_machine_readable_error() -> None:
    with pytest.raises(ValidationError):
        ToolResult(
            request_id=uuid4(),
            execution_id=uuid4(),
            status=ToolStatus.FAILED,
            started_at=datetime.now(timezone.utc),
            completed_at=datetime.now(timezone.utc),
            duration_ms=1,
        )

    assert ToolError(code="INVALID_TOOL_INPUT", message="Invalid input").retryable is False
