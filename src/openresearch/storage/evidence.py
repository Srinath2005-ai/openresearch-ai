"""SQLite persistence for research cases, source records, and reviewed evidence claims."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from openresearch.contracts.evidence import (
    EvidenceClassificationAmendmentEvent,
    EvidenceClassificationAmendmentRequest,
    EvidenceInput,
    EvidenceRecord,
    EvidenceReviewEvent,
    EvidenceReviewRequest,
    ResearchCaseInput,
    ResearchCaseRecord,
    ReviewStatus,
    SourceInput,
    SourceRecord,
)
from openresearch.contracts.model import ModelDataPolicy


class DuplicateSourceError(ValueError):
    """Raised when a DOI or PMID is already registered."""


class SourceNotFoundError(LookupError):
    """Raised when an evidence claim references an unknown source."""


class ResearchCaseNotFoundError(LookupError):
    """Raised when an evidence claim references an unknown research case."""


class EvidenceNotFoundError(LookupError):
    """Raised when an evidence record does not exist."""


class EvidenceConflictError(RuntimeError):
    """Raised when an evidence record is not eligible for amendment."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


class SQLiteEvidenceStore:
    """Local SQLite store with append-only review history.

    Research cases, source metadata, and evidence records are not deleted or
    silently overwritten. Review status changes are retained in a separate
    event table. This store is intended for a single-user local prototype.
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
                CREATE TABLE IF NOT EXISTS research_cases (
                    research_id TEXT PRIMARY KEY,
                    question TEXT NOT NULL,
                    discipline TEXT,
                    context TEXT,
                    constraints_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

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
                    research_id TEXT NOT NULL REFERENCES research_cases(research_id),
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

                CREATE TABLE IF NOT EXISTS evidence_classification_amendments (
                    amendment_id TEXT PRIMARY KEY,
                    evidence_id TEXT NOT NULL REFERENCES evidence(evidence_id),
                    previous_claim_type TEXT NOT NULL,
                    new_claim_type TEXT NOT NULL,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_evidence_research
                    ON evidence(research_id);
                CREATE INDEX IF NOT EXISTS idx_evidence_source
                    ON evidence(source_id);
                CREATE INDEX IF NOT EXISTS idx_evidence_review_status
                    ON evidence(review_status);
                CREATE INDEX IF NOT EXISTS idx_review_events_evidence
                    ON evidence_review_events(evidence_id, created_at);
                """
            )
            columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(research_cases)")
            }
            if "model_data_policy" not in columns:
                connection.execute(
                    "ALTER TABLE research_cases ADD COLUMN "
                    "model_data_policy TEXT NOT NULL DEFAULT 'local_only'"
                )
            if "approved_cloud_providers_json" not in columns:
                connection.execute(
                    "ALTER TABLE research_cases ADD COLUMN "
                    "approved_cloud_providers_json TEXT NOT NULL DEFAULT '[]'"
                )

    @staticmethod
    def _case_from_row(row: sqlite3.Row) -> ResearchCaseRecord:
        data = dict(row)
        data["constraints"] = json.loads(data.pop("constraints_json"))
        data["approved_cloud_providers"] = json.loads(data.pop("approved_cloud_providers_json"))
        return ResearchCaseRecord.model_validate(data)

    @staticmethod
    def _source_from_row(row: sqlite3.Row) -> SourceRecord:
        data = dict(row)
        data["authors"] = json.loads(data.pop("authors_json"))
        return SourceRecord.model_validate(data)

    @staticmethod
    def _evidence_from_row(row: sqlite3.Row) -> EvidenceRecord:
        data = dict(row)
        data["limitations"] = json.loads(data.pop("limitations_json"))
        return EvidenceRecord.model_validate(data)

    def create_case(self, research_case: ResearchCaseInput) -> ResearchCaseRecord:
        """Persist a research question as a case that can own evidence records."""
        record = ResearchCaseRecord(
            **research_case.model_dump(),
            research_id=uuid4(),
            created_at=_utc_now(),
        )
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO research_cases (
                    research_id, question, discipline, context, constraints_json, created_at,
                    model_data_policy, approved_cloud_providers_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(record.research_id),
                    record.question,
                    record.discipline,
                    record.context,
                    json.dumps(record.constraints, ensure_ascii=False),
                    record.created_at.isoformat(),
                    record.model_data_policy.value,
                    json.dumps(record.approved_cloud_providers, ensure_ascii=False),
                ),
            )
        return record

    def list_cases(self, limit: int = 100) -> list[ResearchCaseRecord]:
        """Return the newest research cases first."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM research_cases ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._case_from_row(row) for row in rows]

    def set_case_model_policy(
        self,
        research_id: UUID,
        policy: ModelDataPolicy,
        *,
        approved_cloud_providers: list[str] | tuple[str, ...] = (),
    ) -> ResearchCaseRecord:
        """Update a case policy for trusted application administration only.

        Do not expose this method through an unauthenticated route. A future API
        must require an authenticated workspace owner and verify project access.
        """
        providers = [provider.strip() for provider in approved_cloud_providers]
        if any(not provider or len(provider) > 100 for provider in providers):
            raise ValueError("Cloud provider IDs must be non-empty and at most 100 characters")
        if len(providers) != len(set(providers)):
            raise ValueError("Cloud provider IDs must be unique")
        if policy != ModelDataPolicy.HYBRID_APPROVED and providers:
            raise ValueError("Cloud provider allowlists are valid only for hybrid_approved policy")
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE research_cases
                SET model_data_policy = ?, approved_cloud_providers_json = ?
                WHERE research_id = ?
                """,
                (
                    policy.value,
                    json.dumps(providers, ensure_ascii=False),
                    str(research_id),
                ),
            )
            if cursor.rowcount != 1:
                raise ResearchCaseNotFoundError(f"Research case {research_id} does not exist")
            row = connection.execute(
                "SELECT * FROM research_cases WHERE research_id = ?",
                (str(research_id),),
            ).fetchone()
        return self._case_from_row(row)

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

    def list_sources_for_research(
        self, research_id: UUID, limit: int = 500
    ) -> list[SourceRecord]:
        """Return only sources cited by evidence attached to the requested research case."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT DISTINCT s.*
                FROM sources AS s
                JOIN evidence AS e ON e.source_id = s.source_id
                WHERE e.research_id = ?
                ORDER BY s.created_at DESC, s.source_id
                LIMIT ?
                """,
                (str(research_id), limit),
            ).fetchall()
        return [self._source_from_row(row) for row in rows]

    def add_evidence(self, evidence: EvidenceInput) -> EvidenceRecord:
        """Create a claim record linked to an existing source and research case."""
        record = EvidenceRecord(
            **evidence.model_dump(),
            evidence_id=uuid4(),
            review_status="unreviewed",
            last_reviewed_at=None,
            created_at=_utc_now(),
        )
        with self._connect() as connection:
            research_case = connection.execute(
                "SELECT 1 FROM research_cases WHERE research_id = ?",
                (str(record.research_id),),
            ).fetchone()
            if research_case is None:
                raise ResearchCaseNotFoundError(
                    f"Research case {record.research_id} does not exist"
                )
            source = connection.execute(
                "SELECT 1 FROM sources WHERE source_id = ?",
                (str(record.source_id),),
            ).fetchone()
            if source is None:
                raise SourceNotFoundError(f"Source {record.source_id} is not registered")
            connection.execute(
                """
                INSERT INTO evidence (
                    evidence_id, research_id, source_id, claim_text, claim_type,
                    direction, assessment_level, assessment_basis, study_design,
                    organism_or_population, method_summary, limitations_json,
                    source_locator, curation_method, review_status,
                    last_reviewed_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(record.evidence_id),
                    str(record.research_id),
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
        research_id: UUID | None = None,
        source_id: UUID | None = None,
        review_status: ReviewStatus | None = None,
        limit: int = 100,
    ) -> list[EvidenceRecord]:
        """List evidence, optionally filtered by case, source, and review status."""
        clauses: list[str] = []
        parameters: list[str | int] = []
        if research_id is not None:
            clauses.append("research_id = ?")
            parameters.append(str(research_id))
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

    def get_evidence(self, evidence_id: UUID) -> EvidenceRecord | None:
        """Return one evidence record, or None when it does not exist."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM evidence WHERE evidence_id = ?",
                (str(evidence_id),),
            ).fetchone()
        return self._evidence_from_row(row) if row is not None else None

    def amend_evidence_classification(
        self,
        evidence_id: UUID,
        amendment: EvidenceClassificationAmendmentRequest,
    ) -> EvidenceRecord:
        """Correct an unreviewed claim classification and append an immutable event."""
        now = _utc_now()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM evidence WHERE evidence_id = ?",
                (str(evidence_id),),
            ).fetchone()
            if row is None:
                raise EvidenceNotFoundError(f"Evidence {evidence_id} does not exist")
            if row["review_status"] != "unreviewed":
                raise EvidenceConflictError(
                    "Only unreviewed evidence claims can have their classification amended"
                )
            previous_claim_type = row["claim_type"]
            if previous_claim_type == amendment.claim_type:
                raise ValueError("The claim already has the requested classification")
            connection.execute(
                "UPDATE evidence SET claim_type = ? WHERE evidence_id = ?",
                (amendment.claim_type, str(evidence_id)),
            )
            connection.execute(
                """
                INSERT INTO evidence_classification_amendments (
                    amendment_id, evidence_id, previous_claim_type,
                    new_claim_type, note, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid4()),
                    str(evidence_id),
                    previous_claim_type,
                    amendment.claim_type,
                    amendment.note,
                    now.isoformat(),
                ),
            )
            updated = connection.execute(
                "SELECT * FROM evidence WHERE evidence_id = ?",
                (str(evidence_id),),
            ).fetchone()
        return self._evidence_from_row(updated)

    def list_classification_amendments(
        self,
        evidence_id: UUID,
    ) -> list[EvidenceClassificationAmendmentEvent]:
        """Return immutable classification-correction history for one claim."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM evidence_classification_amendments
                WHERE evidence_id = ?
                ORDER BY created_at ASC, amendment_id ASC
                """,
                (str(evidence_id),),
            ).fetchall()
        return [
            EvidenceClassificationAmendmentEvent.model_validate(
                {
                    **dict(row),
                    "amendment_id": row["amendment_id"],
                    "evidence_id": row["evidence_id"],
                }
            )
            for row in rows
        ]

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
