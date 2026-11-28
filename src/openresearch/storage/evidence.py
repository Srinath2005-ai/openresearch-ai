"""SQLite persistence for immutable source records and reviewed evidence claims."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
from uuid import UUID, uuid4

from openresearch.contracts.evidence import (
    EvidenceInput,
    EvidenceRecord,
    EvidenceReviewEvent,
    EvidenceReviewRequest,
    ReviewStatus,
    SourceInput,
    SourceRecord,
)


class DuplicateSourceError(ValueError):
    """Raised when a DOI or PMID is already registered."""


class SourceNotFoundError(LookupError):
    """Raised when an evidence claim references an unknown source."""


class EvidenceNotFoundError(LookupError):
    """Raised when an evidence record does not exist."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SQLiteEvidenceStore:
    """Small local SQLite store with append-only review history.

    Source metadata and evidence records are never deleted or silently overwritten.
    Review status changes are retained in a separate event table.
    """

    def __init__(self, database_path: str | Path = "data/openresearch.sqlite3") -> None:
        self._database_path = str(database_path)
        if self._database_path != ":memory:":
            Path(self._database_path).expanduser().resolve().parent.mkdir(
                parents=True, exist_ok=True
            )
        self._initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self._database_path, timeout=10.0)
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
                CREATE TABLE IF NOT EXISTS sources (
                    source_id TEXT PRIMARY KEY,
                    source_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    authors_json TEXT NOT NULL,
                    publication_year INTEGER,
                    doi TEXT UNIQUE,
                    pmid TEXT UNIQUE,
                    url TEXT,
                    journal_or_repository TEXT,
                    access_level TEXT NOT NULL,
                    license_or_terms TEXT,
                    accessed_at TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS evidence (
                    evidence_id TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL REFERENCES sources(source_id),
                    claim_text TEXT NOT NULL,
                    claim_type TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    assessment_level TEXT NOT NULL,
                    assessment_basis TEXT,
                    study_design TEXT NOT NULL,
                    organism_or_population TEXT,
                    method_summary TEXT,
                    limitations_json TEXT NOT NULL,
                    source_locator TEXT NOT NULL,
                    curation_method TEXT NOT NULL,
                    review_status TEXT NOT NULL DEFAULT 'unreviewed',
                    last_reviewed_at TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS evidence_review_events (
                    review_event_id TEXT PRIMARY KEY,
                    evidence_id TEXT NOT NULL REFERENCES evidence(evidence_id),
                    previous_status TEXT NOT NULL,
                    new_status TEXT NOT NULL,
                    note TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_evidence_source
                    ON evidence(source_id);
                CREATE INDEX IF NOT EXISTS idx_evidence_review_status
                    ON evidence(review_status);
                CREATE INDEX IF NOT EXISTS idx_review_events_evidence
                    ON evidence_review_events(evidence_id, created_at);
                """
            )

    @staticmethod
    def _source_from_row(row: sqlite3.Row) -> SourceRecord:
        return SourceRecord.model_validate(
            {
                **dict(row),
                "authors": json.loads(row["authors_json"]),
                "accessed_at": row["accessed_at"],
                "created_at": row["created_at"],
            }
        )

    @staticmethod
    def _evidence_from_row(row: sqlite3.Row) -> EvidenceRecord:
        return EvidenceRecord.model_validate(
            {
                **dict(row),
                "limitations": json.loads(row["limitations_json"]),
                "last_reviewed_at": row["last_reviewed_at"],
                "created_at": row["created_at"],
            }
        )

    def add_source(self, source: SourceInput) -> SourceRecord:
        """Register source metadata without downloading or asserting source validity."""
        record = SourceRecord(
            **source.model_dump(),
            source_id=uuid4(),
            created_at=_utc_now(),
        )
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    INSERT INTO sources (
                        source_id, source_type, title, authors_json, publication_year,
                        doi, pmid, url, journal_or_repository, access_level,
                        license_or_terms, accessed_at, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(record.source_id),
                        record.source_type,
                        record.title,
                        json.dumps(record.authors, ensure_ascii=False),
                        record.publication_year,
                        record.doi,
                        record.pmid,
                        str(record.url) if record.url else None,
                        record.journal_or_repository,
                        record.access_level,
                        record.license_or_terms,
                        record.accessed_at.isoformat() if record.accessed_at else None,
                        record.created_at.isoformat(),
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise DuplicateSourceError("A source with this DOI or PMID already exists") from exc
        return record

    def list_sources(self, limit: int = 100) -> list[SourceRecord]:
        """Return the newest source records first."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM sources ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._source_from_row(row) for row in rows]

    def add_evidence(self, evidence: EvidenceInput) -> EvidenceRecord:
        """Create a claim record linked to an existing source."""
        record = EvidenceRecord(
            **evidence.model_dump(),
            evidence_id=uuid4(),
            review_status="unreviewed",
            last_reviewed_at=None,
            created_at=_utc_now(),
        )
        with self._connect() as connection:
            source = connection.execute(
                "SELECT 1 FROM sources WHERE source_id = ?",
                (str(record.source_id),),
            ).fetchone()
            if source is None:
                raise SourceNotFoundError(f"Source {record.source_id} is not registered")
            connection.execute(
                """
                INSERT INTO evidence (
                    evidence_id, source_id, claim_text, claim_type, direction,
                    assessment_level, assessment_basis, study_design,
                    organism_or_population, method_summary, limitations_json,
                    source_locator, curation_method, review_status,
                    last_reviewed_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(record.evidence_id),
                    str(record.source_id),
                    record.claim_text,
                    record.claim_type,
                    record.direction,
                    record.assessment_level,
                    record.assessment_basis,
                    record.study_design,
                    record.organism_or_population,
                    record.method_summary,
                    json.dumps(record.limitations, ensure_ascii=False),
                    record.source_locator,
                    record.curation_method,
                    record.review_status,
                    None,
                    record.created_at.isoformat(),
                ),
            )
        return record

    def list_evidence(
        self,
        *,
        source_id: UUID | None = None,
        review_status: ReviewStatus | None = None,
        limit: int = 100,
    ) -> list[EvidenceRecord]:
        """List evidence records, optionally filtered by source and review status."""
        clauses: list[str] = []
        parameters: list[str | int] = []
        if source_id is not None:
            clauses.append("source_id = ?")
            parameters.append(str(source_id))
        if review_status is not None:
            clauses.append("review_status = ?")
            parameters.append(review_status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        parameters.append(limit)
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM evidence {where} ORDER BY created_at DESC LIMIT ?",
                parameters,
            ).fetchall()
        return [self._evidence_from_row(row) for row in rows]

    def review_evidence(
        self,
        evidence_id: UUID,
        review: EvidenceReviewRequest,
    ) -> EvidenceRecord:
        """Update review state and append an immutable review-history event."""
        now = _utc_now()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM evidence WHERE evidence_id = ?",
                (str(evidence_id),),
            ).fetchone()
            if row is None:
                raise EvidenceNotFoundError(f"Evidence {evidence_id} does not exist")
            previous_status = row["review_status"]
            connection.execute(
                """
                UPDATE evidence
                SET review_status = ?, last_reviewed_at = ?
                WHERE evidence_id = ?
                """,
                (review.status, now.isoformat(), str(evidence_id)),
            )
            connection.execute(
                """
                INSERT INTO evidence_review_events (
                    review_event_id, evidence_id, previous_status,
                    new_status, note, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid4()),
                    str(evidence_id),
                    previous_status,
                    review.status,
                    review.note,
                    now.isoformat(),
                ),
            )
            updated = connection.execute(
                "SELECT * FROM evidence WHERE evidence_id = ?",
                (str(evidence_id),),
            ).fetchone()
        return self._evidence_from_row(updated)

    def list_review_events(self, evidence_id: UUID) -> list[EvidenceReviewEvent]:
        """Return the append-only review history for one evidence record."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM evidence_review_events
                WHERE evidence_id = ?
                ORDER BY created_at ASC, review_event_id ASC
                """,
                (str(evidence_id),),
            ).fetchall()
        return [
            EvidenceReviewEvent.model_validate(
                {
                    "review_event_id": row["review_event_id"],
                    "evidence_id": row["evidence_id"],
                    "previous_status": row["previous_status"],
                    "new_status": row["new_status"],
                    "note": row["note"],
                    "created_at": row["created_at"],
                }
            )
            for row in rows
        ]
