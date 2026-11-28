"""Bounded per-run artifact storage with SHA-256 provenance metadata."""

from __future__ import annotations

import hashlib
import mimetypes
import re
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from openresearch.contracts.execution import ArtifactRecord
from openresearch.storage.execution import SQLiteExecutionStore

_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


class ArtifactStorageError(RuntimeError):
    """Raised when an artifact cannot be safely stored or resolved."""


class ArtifactWorkspace:
    """Private artifact workspace; paths are always resolved beneath one root."""

    def __init__(self, root: str | Path = "artifacts") -> None:
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def run_directory(self, run_id: UUID) -> Path:
        path = (self.root / str(run_id)).resolve()
        if path.parent != self.root:
            raise ArtifactStorageError("Invalid research run identifier")
        path.mkdir(parents=True, exist_ok=True)
        return path

    def inputs_directory(self, run_id: UUID) -> Path:
        path = self.run_directory(run_id) / "inputs"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def outputs_directory(self, run_id: UUID) -> Path:
        path = self.run_directory(run_id) / "outputs"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def step_inputs_directory(self, run_id: UUID, step_id: UUID) -> Path:
        path = (self.run_directory(run_id) / "steps" / str(step_id) / "inputs").resolve()
        try:
            path.relative_to(self.run_directory(run_id))
        except ValueError as exc:
            raise ArtifactStorageError("Step input path escaped the research workspace") from exc
        path.mkdir(parents=True, exist_ok=True)
        return path

    def step_outputs_directory(self, run_id: UUID, step_id: UUID) -> Path:
        path = (self.run_directory(run_id) / "steps" / str(step_id) / "outputs").resolve()
        try:
            path.relative_to(self.run_directory(run_id))
        except ValueError as exc:
            raise ArtifactStorageError("Step output path escaped the research workspace") from exc
        path.mkdir(parents=True, exist_ok=True)
        return path

    def save_upload(
        self,
        run_id: UUID,
        filename: str,
        content: bytes,
        *,
        max_bytes: int,
        preferred_name: str | None = None,
        step_id: UUID | None = None,
    ) -> tuple[Path, str, int]:
        """Write an upload using a sanitized name, bounded size, and SHA-256 checksum."""
        if not content:
            raise ValueError("Uploaded file is empty")
        if len(content) > max_bytes:
            raise ValueError(f"Uploaded file exceeds the {max_bytes}-byte limit")
        base_name = Path(filename.replace(chr(92), "/")).name
        suffix = Path(base_name).suffix.lower()
        stem = Path(base_name).stem
        safe_stem = _SAFE_NAME.sub("_", stem).strip("._-")[:100] or "upload"
        safe_name = preferred_name or f"{safe_stem}_{uuid4().hex[:8]}{suffix}"
        if Path(safe_name).name != safe_name or safe_name in {".", ".."}:
            raise ValueError("Invalid upload filename")
        directory = (
            self.step_inputs_directory(run_id, step_id)
            if step_id is not None
            else self.inputs_directory(run_id)
        )
        path = (directory / safe_name).resolve()
        if path.parent != directory.resolve():
            raise ArtifactStorageError("Upload path escaped the research workspace")
        digest = hashlib.sha256(content).hexdigest()
        path.write_bytes(content)
        return path, digest, len(content)

    def register_file(
        self,
        execution_store: SQLiteExecutionStore,
        *,
        run_id: UUID,
        step_id: UUID | None,
        kind: str,
        path: str | Path,
        provenance: dict | None = None,
    ) -> ArtifactRecord:
        resolved = Path(path).expanduser().resolve()
        try:
            relative = resolved.relative_to(self.root)
        except ValueError as exc:
            raise ArtifactStorageError("Artifact path is outside the private workspace") from exc
        if not resolved.is_file():
            raise ArtifactStorageError("Artifact file does not exist")
        hasher = hashlib.sha256()
        with resolved.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                hasher.update(chunk)
        digest = hasher.hexdigest()
        record = ArtifactRecord(
            run_id=run_id,
            step_id=step_id,
            kind=kind,
            name=resolved.name,
            relative_path=str(relative),
            media_type=mimetypes.guess_type(resolved.name)[0] or "application/octet-stream",
            size_bytes=resolved.stat().st_size,
            sha256=digest,
            provenance=provenance or {},
            created_at=datetime.now(UTC),
        )
        return execution_store.add_artifact(record)

    def resolve_artifact(self, relative_path: str) -> Path:
        """Resolve an artifact path without permitting absolute paths or traversal."""
        candidate = Path(relative_path)
        if candidate.is_absolute():
            raise ArtifactStorageError("Absolute artifact paths are not allowed")
        resolved = (self.root / candidate).resolve()
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise ArtifactStorageError("Artifact path escaped the private workspace") from exc
        if not resolved.is_file():
            raise ArtifactStorageError("Artifact file does not exist")
        return resolved
