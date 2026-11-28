"""SQLite persistence for research execution, approvals, artifacts, and conversations."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from openresearch.contracts.execution import (
    ApprovalRequest,
    ArtifactRecord,
    ConversationCreate,
    ConversationMessageRecord,
    ConversationRecord,
    ResearchRunInput,
    ResearchRunRecord,
    ResearchStepRecord,
    RunEventRecord,
)


class WorkflowNotFoundError(LookupError):
    """Raised when a workflow object does not exist."""


class WorkflowConflictError(ValueError):
    """Raised when a requested lifecycle transition is not allowed."""


def _now() -> datetime:
    return datetime.now(UTC)


class SQLiteExecutionStore:
    """Single-user local store for research lifecycle state and reproducibility metadata."""

    def __init__(self, database_path: str | Path = "data/openresearch.sqlite3") -> None:
        self._database_path = str(database_path)
        if self._database_path != ":memory:":
            Path(self._database_path).expanduser().resolve().parent.mkdir(
                parents=True, exist_ok=True
            )
        self._initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self._database_path, timeout=15.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS research_runs (
                    run_id TEXT PRIMARY KEY,
                    research_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    request_json TEXT NOT NULL,
                    plan_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS research_steps (
                    step_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES research_runs(run_id),
                    ordinal INTEGER NOT NULL,
                    step_key TEXT NOT NULL,
                    title TEXT NOT NULL,
                    objective TEXT NOT NULL,
                    method TEXT NOT NULL,
                    execution_operation TEXT,
                    status TEXT NOT NULL,
                    approval_status TEXT NOT NULL,
                    approval_reason TEXT,
                    input_manifest_json TEXT NOT NULL,
                    output_manifest_json TEXT NOT NULL,
                    error_message TEXT,
                    started_at TEXT,
                    finished_at TEXT,
                    created_at TEXT NOT NULL,
                    UNIQUE(run_id, ordinal),
                    UNIQUE(run_id, step_key)
                );
                CREATE TABLE IF NOT EXISTS run_events (
                    event_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES research_runs(run_id),
                    step_id TEXT,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    detail_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS run_artifacts (
                    artifact_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES research_runs(run_id),
                    step_id TEXT,
                    kind TEXT NOT NULL,
                    name TEXT NOT NULL,
                    relative_path TEXT NOT NULL,
                    media_type TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    sha256 TEXT NOT NULL,
                    provenance_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS conversations (
                    conversation_id TEXT PRIMARY KEY,
                    research_id TEXT,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS conversation_messages (
                    message_id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL REFERENCES conversations(conversation_id),
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    modality TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_runs_research ON research_runs(research_id);
                CREATE INDEX IF NOT EXISTS idx_steps_run ON research_steps(run_id, ordinal);
                CREATE INDEX IF NOT EXISTS idx_events_run ON run_events(run_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_artifacts_run ON run_artifacts(run_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_messages_conversation
                    ON conversation_messages(conversation_id, created_at);
                """
            )
            step_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(research_steps)")
            }
            if "execution_operation" not in step_columns:
                connection.execute("ALTER TABLE research_steps ADD COLUMN execution_operation TEXT")

    @staticmethod
    def _event(
        run_id: UUID,
        event_type: str,
        *,
        step_id: UUID | None = None,
        detail: dict | None = None,
        actor: str = "owner",
    ) -> RunEventRecord:
        return RunEventRecord(
            event_id=uuid4(),
            run_id=run_id,
            step_id=step_id,
            event_type=event_type,
            actor=actor,
            detail=detail or {},
            created_at=_now(),
        )

    @staticmethod
    def _step_from_row(row: sqlite3.Row) -> ResearchStepRecord:
        data = dict(row)
        data["key"] = data.pop("step_key")
        data["input_manifest"] = json.loads(data.pop("input_manifest_json"))
        data["output_manifest"] = json.loads(data.pop("output_manifest_json"))
        return ResearchStepRecord.model_validate(data)

    @staticmethod
    def _artifact_from_row(row: sqlite3.Row) -> ArtifactRecord:
        data = dict(row)
        data["provenance"] = json.loads(data.pop("provenance_json"))
        return ArtifactRecord.model_validate(data)

    def _get_run_row(self, connection: sqlite3.Connection, run_id: UUID) -> sqlite3.Row:
        row = connection.execute(
            "SELECT * FROM research_runs WHERE run_id = ?", (str(run_id),)
        ).fetchone()
        if row is None:
            raise WorkflowNotFoundError(f"Research run {run_id} does not exist")
        return row

    def create_run(self, run_input: ResearchRunInput) -> ResearchRunRecord:
        """Persist the exact plan snapshot and create a step record for each plan step."""
        run_id = uuid4()
        now = _now()
        steps: list[ResearchStepRecord] = []
        for ordinal, proposed in enumerate(run_input.plan.steps, start=1):
            gated = proposed.approval_required
            steps.append(
                ResearchStepRecord(
                    run_id=run_id,
                    ordinal=ordinal,
                    key=f"plan_step_{ordinal}",
                    title=proposed.title,
                    objective=proposed.objective,
                    method=proposed.method,
                    status="awaiting_approval" if gated else "pending",
                    approval_status="pending" if gated else "not_required",
                    approval_reason=proposed.approval_reason,
                    execution_operation=proposed.execution_operation,
                    created_at=now,
                )
            )
        run_status = (
            "awaiting_approval"
            if any(step.approval_status == "pending" for step in steps)
            else "draft"
        )
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO research_runs (
                    run_id, research_id, title, request_json, plan_json, status,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(run_id),
                    str(run_input.research_id),
                    run_input.title,
                    run_input.request.model_dump_json(),
                    run_input.plan.model_dump_json(),
                    run_status,
                    now.isoformat(),
                    now.isoformat(),
                ),
            )
            for step in steps:
                connection.execute(
                    """
                    INSERT INTO research_steps (
                        step_id, run_id, ordinal, step_key, title, objective, method,
                        execution_operation, status, approval_status, approval_reason,
                        input_manifest_json, output_manifest_json, error_message,
                        started_at, finished_at, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(step.step_id),
                        str(run_id),
                        step.ordinal,
                        step.key,
                        step.title,
                        step.objective,
                        step.method,
                        step.execution_operation,
                        step.status,
                        step.approval_status,
                        step.approval_reason,
                        "{}",
                        "{}",
                        None,
                        None,
                        None,
                        now.isoformat(),
                    ),
                )
            event = self._event(
                run_id,
                "run_created",
                detail={
                    "research_id": str(run_input.research_id),
                    "step_count": len(steps),
                    "approval_required": sum(step.approval_status == "pending" for step in steps),
                },
            )
            self._insert_event(connection, event)
        return self.get_run(run_id)

    def _insert_event(self, connection: sqlite3.Connection, event: RunEventRecord) -> None:
        connection.execute(
            """
            INSERT INTO run_events (
                event_id, run_id, step_id, event_type, actor, detail_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(event.event_id),
                str(event.run_id),
                str(event.step_id) if event.step_id else None,
                event.event_type,
                event.actor,
                json.dumps(event.detail, ensure_ascii=False),
                event.created_at.isoformat(),
            ),
        )

    def get_run(self, run_id: UUID) -> ResearchRunRecord:
        with self._connect() as connection:
            row = self._get_run_row(connection, run_id)
            step_rows = connection.execute(
                "SELECT * FROM research_steps WHERE run_id = ? ORDER BY ordinal",
                (str(run_id),),
            ).fetchall()
        return ResearchRunRecord.model_validate(
            {
                "run_id": row["run_id"],
                "research_id": row["research_id"],
                "title": row["title"],
                "request": json.loads(row["request_json"]),
                "plan": json.loads(row["plan_json"]),
                "status": row["status"],
                "steps": [self._step_from_row(step) for step in step_rows],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
        )

    def list_runs(
        self,
        research_id: UUID | None = None,
        limit: int = 100,
    ) -> list[ResearchRunRecord]:
        with self._connect() as connection:
            if research_id is None:
                rows = connection.execute(
                    "SELECT run_id FROM research_runs ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT run_id FROM research_runs
                    WHERE research_id = ? ORDER BY created_at DESC LIMIT ?
                    """,
                    (str(research_id), limit),
                ).fetchall()
        return [self.get_run(UUID(row["run_id"])) for row in rows]

    def decide_approval(
        self,
        run_id: UUID,
        step_id: UUID,
        decision: ApprovalRequest,
    ) -> ResearchRunRecord:
        now = _now()
        with self._connect() as connection:
            run = self._get_run_row(connection, run_id)
            step = connection.execute(
                "SELECT * FROM research_steps WHERE run_id = ? AND step_id = ?",
                (str(run_id), str(step_id)),
            ).fetchone()
            if step is None:
                raise WorkflowNotFoundError(f"Step {step_id} does not exist in run {run_id}")
            if step["approval_status"] != "pending":
                raise WorkflowConflictError("This step does not have a pending approval")
            approved = decision.decision == "approve"
            new_approval = "approved" if approved else "rejected"
            new_status = "approved" if approved else "skipped"
            connection.execute(
                """
                UPDATE research_steps SET approval_status = ?, status = ?
                WHERE step_id = ?
                """,
                (new_approval, new_status, str(step_id)),
            )
            self._insert_event(
                connection,
                self._event(
                    run_id,
                    "approval_granted" if approved else "approval_rejected",
                    step_id=step_id,
                    detail={"rationale": decision.rationale},
                ),
            )
            remaining = connection.execute(
                """
                SELECT COUNT(*) AS pending_count FROM research_steps
                WHERE run_id = ? AND approval_status = 'pending'
                """,
                (str(run_id),),
            ).fetchone()["pending_count"]
            any_rejected = connection.execute(
                """
                SELECT COUNT(*) AS rejected_count FROM research_steps
                WHERE run_id = ? AND approval_status = 'rejected'
                """,
                (str(run_id),),
            ).fetchone()["rejected_count"]
            if remaining:
                status = "awaiting_approval"
            else:
                status = "cancelled" if any_rejected else "approved"
            connection.execute(
                "UPDATE research_runs SET status = ?, updated_at = ? WHERE run_id = ?",
                (status, now.isoformat(), str(run_id)),
            )
            self._insert_event(
                connection,
                self._event(
                    run_id,
                    "run_approval_state_changed",
                    detail={"previous_status": run["status"], "new_status": status},
                ),
            )
        return self.get_run(run_id)

    def list_events(self, run_id: UUID) -> list[RunEventRecord]:
        with self._connect() as connection:
            self._get_run_row(connection, run_id)
            rows = connection.execute(
                "SELECT * FROM run_events WHERE run_id = ? ORDER BY created_at, event_id",
                (str(run_id),),
            ).fetchall()
        return [
            RunEventRecord.model_validate(
                {
                    "event_id": row["event_id"],
                    "run_id": row["run_id"],
                    "step_id": row["step_id"],
                    "event_type": row["event_type"],
                    "actor": row["actor"],
                    "detail": json.loads(row["detail_json"]),
                    "created_at": row["created_at"],
                }
            )
            for row in rows
        ]

    def add_artifact(self, artifact: ArtifactRecord) -> ArtifactRecord:
        with self._connect() as connection:
            self._get_run_row(connection, artifact.run_id)
            connection.execute(
                """
                INSERT INTO run_artifacts (
                    artifact_id, run_id, step_id, kind, name, relative_path, media_type,
                    size_bytes, sha256, provenance_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(artifact.artifact_id),
                    str(artifact.run_id),
                    str(artifact.step_id) if artifact.step_id else None,
                    artifact.kind,
                    artifact.name,
                    artifact.relative_path,
                    artifact.media_type,
                    artifact.size_bytes,
                    artifact.sha256,
                    json.dumps(artifact.provenance, ensure_ascii=False),
                    artifact.created_at.isoformat(),
                ),
            )
        return artifact

    def list_artifacts(self, run_id: UUID) -> list[ArtifactRecord]:
        with self._connect() as connection:
            self._get_run_row(connection, run_id)
            rows = connection.execute(
                "SELECT * FROM run_artifacts WHERE run_id = ? ORDER BY created_at",
                (str(run_id),),
            ).fetchall()
        return [self._artifact_from_row(row) for row in rows]

    def start_step(
        self,
        run_id: UUID,
        step_id: UUID,
        *,
        expected_operation: str | None = None,
    ) -> ResearchRunRecord:
        """Start a step only when its persisted operation matches the calling executor."""
        now = _now()
        with self._connect() as connection:
            run = self._get_run_row(connection, run_id)
            step = connection.execute(
                "SELECT * FROM research_steps WHERE run_id = ? AND step_id = ?",
                (str(run_id), str(step_id)),
            ).fetchone()
            if step is None:
                raise WorkflowNotFoundError(f"Step {step_id} does not exist in run {run_id}")
            stored_operation = step["execution_operation"]
            if stored_operation is not None and expected_operation != stored_operation:
                raise WorkflowConflictError(
                    "The approved step is bound to a different scientific operation"
                )
            if expected_operation is not None and stored_operation != expected_operation:
                raise WorkflowConflictError(
                    "This research step was not created for the requested scientific operation"
                )
            if run["status"] in {"completed", "failed", "cancelled"}:
                raise WorkflowConflictError(f"Cannot start a step in a {run['status']} run")
            if run["status"] == "awaiting_approval":
                raise WorkflowConflictError("The run still has pending approval decisions")
            if step["approval_status"] in {"pending", "rejected"}:
                raise WorkflowConflictError("This step has not been approved for execution")
            if step["status"] not in {"pending", "approved"}:
                raise WorkflowConflictError(f"Cannot start a step with status {step['status']}")
            connection.execute(
                """
                UPDATE research_steps
                SET status = 'running', started_at = ?, error_message = NULL
                WHERE step_id = ?
                """,
                (now.isoformat(), str(step_id)),
            )
            connection.execute(
                "UPDATE research_runs SET status = 'running', updated_at = ? WHERE run_id = ?",
                (now.isoformat(), str(run_id)),
            )
            self._insert_event(
                connection,
                self._event(
                    run_id,
                    "step_started",
                    step_id=step_id,
                    detail={"execution_operation": stored_operation},
                ),
            )
        return self.get_run(run_id)

    def complete_step(
        self,
        run_id: UUID,
        step_id: UUID,
        output_manifest: dict,
    ) -> ResearchRunRecord:
        """Complete a running step and derive the overall run status."""
        now = _now()
        with self._connect() as connection:
            self._get_run_row(connection, run_id)
            step = connection.execute(
                "SELECT * FROM research_steps WHERE run_id = ? AND step_id = ?",
                (str(run_id), str(step_id)),
            ).fetchone()
            if step is None:
                raise WorkflowNotFoundError(f"Step {step_id} does not exist in run {run_id}")
            if step["status"] != "running":
                raise WorkflowConflictError("Only a running step can be completed")
            connection.execute(
                """
                UPDATE research_steps
                SET status = 'completed', output_manifest_json = ?, finished_at = ?
                WHERE step_id = ?
                """,
                (json.dumps(output_manifest, ensure_ascii=False), now.isoformat(), str(step_id)),
            )
            remaining = connection.execute(
                """
                SELECT COUNT(*) AS n FROM research_steps
                WHERE run_id = ? AND status NOT IN ('completed', 'skipped')
                """,
                (str(run_id),),
            ).fetchone()["n"]
            status = "completed" if remaining == 0 else "running"
            connection.execute(
                "UPDATE research_runs SET status = ?, updated_at = ? WHERE run_id = ?",
                (status, now.isoformat(), str(run_id)),
            )
            self._insert_event(
                connection,
                self._event(
                    run_id,
                    "step_completed",
                    step_id=step_id,
                    detail={"output_manifest": output_manifest},
                ),
            )
        return self.get_run(run_id)

    def fail_step(
        self,
        run_id: UUID,
        step_id: UUID,
        error_message: str,
    ) -> ResearchRunRecord:
        """Record a failed step without hiding the error from the run history."""
        now = _now()
        bounded_error = error_message[:4_000]
        with self._connect() as connection:
            self._get_run_row(connection, run_id)
            step = connection.execute(
                "SELECT * FROM research_steps WHERE run_id = ? AND step_id = ?",
                (str(run_id), str(step_id)),
            ).fetchone()
            if step is None:
                raise WorkflowNotFoundError(f"Step {step_id} does not exist in run {run_id}")
            if step["status"] != "running":
                raise WorkflowConflictError("Only a running step can be marked failed")
            connection.execute(
                """
                UPDATE research_steps
                SET status = 'failed', error_message = ?, finished_at = ?
                WHERE step_id = ?
                """,
                (bounded_error, now.isoformat(), str(step_id)),
            )
            connection.execute(
                "UPDATE research_runs SET status = 'failed', updated_at = ? WHERE run_id = ?",
                (now.isoformat(), str(run_id)),
            )
            self._insert_event(
                connection,
                self._event(
                    run_id,
                    "step_failed",
                    step_id=step_id,
                    detail={"error_message": bounded_error},
                ),
            )
        return self.get_run(run_id)

    def get_artifact(self, run_id: UUID, artifact_id: UUID) -> ArtifactRecord:
        """Return one artifact only when it belongs to the selected run."""
        with self._connect() as connection:
            self._get_run_row(connection, run_id)
            row = connection.execute(
                "SELECT * FROM run_artifacts WHERE run_id = ? AND artifact_id = ?",
                (str(run_id), str(artifact_id)),
            ).fetchone()
        if row is None:
            raise WorkflowNotFoundError(f"Artifact {artifact_id} does not exist in run {run_id}")
        return self._artifact_from_row(row)

    def record_event(
        self,
        run_id: UUID,
        event_type: str,
        *,
        detail: dict | None = None,
        step_id: UUID | None = None,
        actor: str = "owner",
    ) -> RunEventRecord:
        """Append an event to a run timeline."""
        event = self._event(
            run_id,
            event_type,
            detail=detail,
            step_id=step_id,
            actor=actor,
        )
        with self._connect() as connection:
            self._get_run_row(connection, run_id)
            self._insert_event(connection, event)
        return event

    def create_conversation(self, request: ConversationCreate) -> ConversationRecord:
        now = _now()
        record = ConversationRecord(
            conversation_id=uuid4(),
            research_id=request.research_id,
            title=request.title,
            created_at=now,
            updated_at=now,
        )
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO conversations (
                    conversation_id, research_id, title, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    str(record.conversation_id),
                    str(record.research_id) if record.research_id else None,
                    record.title,
                    now.isoformat(),
                    now.isoformat(),
                ),
            )
        return record

    def get_conversation(self, conversation_id: UUID) -> ConversationRecord:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM conversations WHERE conversation_id = ?",
                (str(conversation_id),),
            ).fetchone()
        if row is None:
            raise WorkflowNotFoundError(f"Conversation {conversation_id} does not exist")
        return ConversationRecord.model_validate(
            {
                "conversation_id": row["conversation_id"],
                "research_id": row["research_id"],
                "title": row["title"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
        )

    def list_conversations(self, limit: int = 100) -> list[ConversationRecord]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM conversations ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            ConversationRecord.model_validate(
                {
                    "conversation_id": row["conversation_id"],
                    "research_id": row["research_id"],
                    "title": row["title"],
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                }
            )
            for row in rows
        ]

    def add_message(
        self,
        conversation_id: UUID,
        role: str,
        content: str,
        modality: str = "text",
    ) -> ConversationMessageRecord:
        self.get_conversation(conversation_id)
        record = ConversationMessageRecord(
            message_id=uuid4(),
            conversation_id=conversation_id,
            role=role,
            content=content,
            modality=modality,
            created_at=_now(),
        )
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO conversation_messages (
                    message_id, conversation_id, role, content, modality, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    str(record.message_id),
                    str(conversation_id),
                    role,
                    content,
                    modality,
                    record.created_at.isoformat(),
                ),
            )
            connection.execute(
                "UPDATE conversations SET updated_at = ? WHERE conversation_id = ?",
                (record.created_at.isoformat(), str(conversation_id)),
            )
        return record

    def list_messages(
        self,
        conversation_id: UUID,
        limit: int = 100,
    ) -> list[ConversationMessageRecord]:
        self.get_conversation(conversation_id)
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM conversation_messages
                WHERE conversation_id = ? ORDER BY created_at DESC LIMIT ?
                """,
                (str(conversation_id), limit),
            ).fetchall()
        rows.reverse()
        return [
            ConversationMessageRecord.model_validate(
                {
                    "message_id": row["message_id"],
                    "conversation_id": row["conversation_id"],
                    "role": row["role"],
                    "content": row["content"],
                    "modality": row["modality"],
                    "created_at": row["created_at"],
                }
            )
            for row in rows
        ]

    def list_chat_messages_for_model(self, conversation_id: UUID, limit: int = 20) -> list[dict]:
        """Return bounded role/content messages for a model prompt."""
        messages = self.list_messages(conversation_id, limit=limit)
        return [{"role": message.role, "content": message.content} for message in messages]
