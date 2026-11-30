"""Unit tests for the research-scoped evidence ledger."""

from uuid import uuid4

import pytest

from openresearch.contracts.evidence import (
    EvidenceClassificationAmendmentRequest,
    EvidenceInput,
    EvidenceReviewRequest,
    ResearchCaseInput,
    SourceInput,
)
from openresearch.contracts.model import ModelDataPolicy
from openresearch.storage.evidence import (
    DuplicateSourceError,
    EvidenceConflictError,
    EvidenceNotFoundError,
    ResearchCaseNotFoundError,
    SourceNotFoundError,
    SQLiteEvidenceStore,
)


def create_case(store: SQLiteEvidenceStore):
    return store.create_case(
        ResearchCaseInput(
            question="Investigate the evidence for OSMR involvement in schizophrenia.",
            discipline="neuroscience",
            constraints=["Do not infer causality from association alone."],
        )
    )


def create_source(store: SQLiteEvidenceStore):
    return store.add_source(
        SourceInput(
            source_type="journal_article",
            title="A study of a biological pathway",
            authors=["Example Author"],
            publication_year=2024,
            doi="https://doi.org/10.1234/Example.001",
            journal_or_repository="Example Journal",
            access_level="abstract",
        )
    )


def create_evidence(research_id, source_id):
    return EvidenceInput(
        research_id=research_id,
        source_id=source_id,
        claim_text="The study reports an association in the sampled population.",
        claim_type="association",
        direction="supports",
        assessment_level="moderate",
        assessment_basis="Observational study with a limited sample and measured covariates.",
        study_design="case-control",
        organism_or_population="Human participants",
        method_summary="Case-control association analysis.",
        limitations=["The design does not establish causality."],
        source_locator="Abstract; Results section",
        curation_method="human_entered",
    )


def test_source_normalizes_doi_and_requires_stable_identifier() -> None:
    source = SourceInput(
        source_type="journal_article",
        title="A study of a biological pathway",
        doi="https://doi.org/10.1234/Example.001",
    )

    assert source.doi == "10.1234/example.001"

    with pytest.raises(ValueError, match="stable source identifier"):
        SourceInput(
            source_type="journal_article",
            title="A study without a stable identifier",
        )


def test_assessment_requires_an_explicit_basis() -> None:
    with pytest.raises(ValueError, match="assessment_basis"):
        EvidenceInput(
            research_id=uuid4(),
            source_id=uuid4(),
            claim_text="A sufficiently long paraphrased scientific claim.",
            claim_type="observation",
            direction="unclear",
            assessment_level="high",
            study_design="unknown",
            source_locator="Abstract",
        )


def test_evidence_is_persisted_scoped_and_unreviewed_by_default(tmp_path) -> None:
    database_path = tmp_path / "evidence.sqlite3"
    store = SQLiteEvidenceStore(database_path)
    case = create_case(store)
    source = create_source(store)

    evidence = store.add_evidence(create_evidence(case.research_id, source.source_id))

    assert evidence.review_status == "unreviewed"
    assert evidence.research_id == case.research_id
    assert evidence.source_id == source.source_id
    assert store.list_evidence(research_id=case.research_id) == [evidence]

    reopened_store = SQLiteEvidenceStore(database_path)
    assert reopened_store.list_cases() == [case]
    assert reopened_store.list_sources() == [source]
    assert reopened_store.list_evidence(research_id=case.research_id) == [evidence]


def test_sources_for_research_excludes_sources_only_used_by_other_projects(tmp_path) -> None:
    store = SQLiteEvidenceStore(tmp_path / "evidence-scope.sqlite3")
    case_a = create_case(store)
    case_b = create_case(store)
    source_a = create_source(store)
    source_b = store.add_source(
        SourceInput(
            source_type="journal_article",
            title="A different study for another project",
            doi="10.1234/another.project.source",
        )
    )
    store.add_evidence(create_evidence(case_a.research_id, source_a.source_id))
    store.add_evidence(create_evidence(case_b.research_id, source_b.source_id))

    assert store.list_sources_for_research(case_a.research_id) == [source_a]
    assert store.list_sources_for_research(case_b.research_id) == [source_b]


def test_duplicate_doi_is_rejected(tmp_path) -> None:
    store = SQLiteEvidenceStore(tmp_path / "evidence.sqlite3")
    create_source(store)

    with pytest.raises(DuplicateSourceError):
        create_source(store)


def test_evidence_requires_an_existing_case_and_source(tmp_path) -> None:
    store = SQLiteEvidenceStore(tmp_path / "evidence.sqlite3")
    case = create_case(store)
    source = create_source(store)

    with pytest.raises(ResearchCaseNotFoundError):
        store.add_evidence(create_evidence(uuid4(), source.source_id))

    with pytest.raises(SourceNotFoundError):
        store.add_evidence(create_evidence(case.research_id, uuid4()))


def test_review_decisions_are_recorded_as_append_only_events(tmp_path) -> None:
    store = SQLiteEvidenceStore(tmp_path / "evidence.sqlite3")
    case = create_case(store)
    source = create_source(store)
    evidence = store.add_evidence(create_evidence(case.research_id, source.source_id))

    accepted = store.review_evidence(
        evidence.evidence_id,
        EvidenceReviewRequest(
            status="accepted",
            note="Claim location and study design were checked against the source.",
        ),
    )
    needs_revision = store.review_evidence(
        evidence.evidence_id,
        EvidenceReviewRequest(
            status="needs_revision",
            note="Clarify the population before using this claim.",
        ),
    )

    events = store.list_review_events(evidence.evidence_id)
    assert accepted.review_status == "accepted"
    assert needs_revision.review_status == "needs_revision"
    assert [(event.previous_status, event.new_status) for event in events] == [
        ("unreviewed", "accepted"),
        ("accepted", "needs_revision"),
    ]
    assert events[0].note.startswith("Claim location")


def test_unreviewed_evidence_classification_amendment_is_audited(tmp_path) -> None:
    store = SQLiteEvidenceStore(tmp_path / "amendment.sqlite3")
    case = create_case(store)
    source = create_source(store)
    original = create_evidence(case.research_id, source.source_id).model_copy(
        update={"claim_type": "observation"}
    )
    evidence = store.add_evidence(original)

    amended = store.amend_evidence_classification(
        evidence.evidence_id,
        EvidenceClassificationAmendmentRequest(
            claim_type="association",
            note=(
                "Corrected to association because the claim reports a subgroup-level relationship."
            ),
        ),
    )

    assert amended.claim_type == "association"
    assert amended.review_status == "unreviewed"
    events = store.list_classification_amendments(evidence.evidence_id)
    assert len(events) == 1
    assert events[0].previous_claim_type == "observation"
    assert events[0].new_claim_type == "association"
    assert "Corrected to association" in events[0].note


def test_reviewed_evidence_classification_cannot_be_amended(tmp_path) -> None:
    store = SQLiteEvidenceStore(tmp_path / "reviewed-amendment.sqlite3")
    case = create_case(store)
    source = create_source(store)
    evidence = store.add_evidence(create_evidence(case.research_id, source.source_id))
    store.review_evidence(
        evidence.evidence_id,
        EvidenceReviewRequest(
            status="accepted",
            note="Reviewed against the source.",
        ),
    )

    with pytest.raises(EvidenceConflictError, match="Only unreviewed"):
        store.amend_evidence_classification(
            evidence.evidence_id,
            EvidenceClassificationAmendmentRequest(
                claim_type="observation",
                note="Attempt to alter an already reviewed claim.",
            ),
        )


def test_classification_amendment_rejects_unknown_evidence(tmp_path) -> None:
    store = SQLiteEvidenceStore(tmp_path / "missing-amendment.sqlite3")

    with pytest.raises(EvidenceNotFoundError):
        store.amend_evidence_classification(
            uuid4(),
            EvidenceClassificationAmendmentRequest(
                claim_type="association",
                note="Correct classification.",
            ),
        )


def test_research_case_model_policy_defaults_to_local_only_and_persists(tmp_path) -> None:
    database_path = tmp_path / "policy.sqlite3"
    store = SQLiteEvidenceStore(database_path)
    case = create_case(store)

    assert case.model_data_policy == ModelDataPolicy.LOCAL_ONLY
    assert case.approved_cloud_providers == []
    assert SQLiteEvidenceStore(database_path).list_cases() == [case]


def test_trusted_case_policy_update_requires_explicit_hybrid_allowlist(tmp_path) -> None:
    store = SQLiteEvidenceStore(tmp_path / "policy.sqlite3")
    case = create_case(store)

    with pytest.raises(ValueError, match="only for hybrid_approved"):
        store.set_case_model_policy(
            case.research_id,
            ModelDataPolicy.CLOUD_ALLOWED,
            approved_cloud_providers=["cloud"],
        )

    with pytest.raises(ValueError, match="must be unique"):
        store.set_case_model_policy(
            case.research_id,
            ModelDataPolicy.HYBRID_APPROVED,
            approved_cloud_providers=["cloud", "cloud"],
        )

    updated = store.set_case_model_policy(
        case.research_id,
        ModelDataPolicy.HYBRID_APPROVED,
        approved_cloud_providers=["cloud-eu"],
    )
    assert updated.model_data_policy == ModelDataPolicy.HYBRID_APPROVED
    assert updated.approved_cloud_providers == ["cloud-eu"]
    assert store.list_cases()[0] == updated


def test_trusted_case_policy_update_rejects_unknown_case(tmp_path) -> None:
    store = SQLiteEvidenceStore(tmp_path / "policy.sqlite3")

    with pytest.raises(ResearchCaseNotFoundError):
        store.set_case_model_policy(uuid4(), ModelDataPolicy.CLOUD_ALLOWED)
