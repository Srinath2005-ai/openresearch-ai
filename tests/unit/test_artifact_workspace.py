"""Tests for safe per-run artifact storage."""

import hashlib

import pytest

from openresearch.storage.artifacts import ArtifactStorageError, ArtifactWorkspace


def test_upload_is_saved_in_step_workspace_with_checksum(tmp_path) -> None:
    workspace = ArtifactWorkspace(tmp_path / "private-artifacts")
    from uuid import uuid4

    run_id = uuid4()
    step_id = uuid4()
    data = b"sample-count-data"
    path, digest, size = workspace.save_upload(
        run_id,
        r"..\raw\counts.tsv",
        data,
        max_bytes=100,
        step_id=step_id,
    )

    assert path.is_file()
    assert path.parent == workspace.step_inputs_directory(run_id, step_id)
    assert digest == hashlib.sha256(data).hexdigest()
    assert size == len(data)


def test_artifact_resolver_rejects_path_traversal(tmp_path) -> None:
    workspace = ArtifactWorkspace(tmp_path / "private-artifacts")

    with pytest.raises(ArtifactStorageError):
        workspace.resolve_artifact("../outside.txt")


def test_upload_size_limit_is_enforced(tmp_path) -> None:
    workspace = ArtifactWorkspace(tmp_path / "private-artifacts")
    from uuid import uuid4

    with pytest.raises(ValueError, match="exceeds"):
        workspace.save_upload(uuid4(), "counts.tsv", b"12345", max_bytes=4)
