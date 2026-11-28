"""Tests for persistent research lifecycle and conversational state."""

import pytest

from openresearch.contracts.execution import (
    ApprovalRequest,
    ConversationCreate,
    ResearchRunInput,
)
from openresearch.contracts.research import ResearchPlan, ResearchRequest
from openresearch.storage.execution import (
    SQLiteExecutionStore,
    WorkflowConflictError,
)


def make_run_input() -> ResearchRunInput:
    request = ResearchRequest(
        question="Investigate the evidence for OSMR in schizophrenia.",
        discipline="neuroscience",
    )
    plan = ResearchPlan(
        summary="A cautious evidence-led investigation plan.",
        steps=[
            {
                "title": "Search relevant literature",
                "objective": "Identify relevant primary and review publications.",
                "method": "Search PubMed with a documented query and screen the metadata.",
                "inputs_needed": ["Search query"],
                "expected_outputs": ["Candidate publication list"],
                "approval_required": True,
                "approval_reason": "External service retrieval requires user approval.",
            },
            {
                "title": "Inspect supplied evidence",
                "objective": "Check study designs and claim locations.",
                "method": "Review each source and capture its relevant claim and limitations.",
                "inputs_needed": ["Saved sources"],
                "expected_outputs": ["Claim-level evidence records"],
                "approval_required": False,
                "approval_reason": None,
            },
        ],
    )
    from uuid import uuid4

    return ResearchRunInput(
        research_id=uuid4(),
        title="OSMR evidence investigation",
        request=request,
        plan=plan,
    )


def test_run_persists_plan_steps_and_approval_history(tmp_path) -> None:
    database = tmp_path / "execution.sqlite3"
    store = SQLiteExecutionStore(database)
    run = store.create_run(make_run_input())

    assert run.status == "awaiting_approval"
    assert len(run.steps) == 2
    gated = run.steps[0]
    assert gated.approval_status == "pending"
    assert gated.status == "awaiting_approval"
    assert run.steps[1].approval_status == "not_required"

    approved = store.decide_approval(
        run.run_id,
        gated.step_id,
        ApprovalRequest(
            decision="approve",
            rationale="The search is limited to PubMed metadata and will be screened manually.",
        ),
    )
    assert approved.status == "approved"
    assert approved.steps[0].approval_status == "approved"
    assert approved.steps[0].status == "approved"

    running = store.start_step(run.run_id, gated.step_id)
    assert running.status == "running"
    assert running.steps[0].status == "running"

    completed = store.complete_step(
        run.run_id,
        gated.step_id,
        {"candidate_count": 12, "search_query": "OSMR AND schizophrenia"},
    )
    assert completed.steps[0].status == "completed"
    assert completed.status == "running"

    events = store.list_events(run.run_id)
    assert [event.event_type for event in events] == [
        "run_created",
        "approval_granted",
        "run_approval_state_changed",
        "step_started",
        "step_completed",
    ]

    reopened = SQLiteExecutionStore(database).get_run(run.run_id)
    assert reopened.plan == run.plan
    assert reopened.steps[0].output_manifest["candidate_count"] == 12


def test_approval_is_bound_to_the_specific_execution_operation(tmp_path) -> None:
    store = SQLiteExecutionStore(tmp_path / "execution.sqlite3")
    run_input = make_run_input()
    executable_step = run_input.plan.steps[0].model_copy(
        update={"execution_operation": "geo_series_matrix_download"}
    )
    plan = run_input.plan.model_copy(update={"steps": [executable_step]})
    run = store.create_run(run_input.model_copy(update={"plan": plan}))
    step = run.steps[0]

    assert step.execution_operation == "geo_series_matrix_download"
    approved = store.decide_approval(
        run.run_id,
        step.step_id,
        ApprovalRequest(
            decision="approve",
            rationale="Approve only the reviewed GEO Series Matrix retrieval operation.",
        ),
    )
    assert approved.steps[0].approval_status == "approved"

    try:
        store.start_step(
            run.run_id,
            step.step_id,
            expected_operation="vina_docking",
        )
    except WorkflowConflictError as exc:
        assert "different scientific operation" in str(exc)
    else:
        raise AssertionError("An approval must not authorize a different operation")

    started = store.start_step(
        run.run_id,
        step.step_id,
        expected_operation="geo_series_matrix_download",
    )
    assert started.steps[0].status == "running"


def test_executable_plan_step_cannot_omit_human_approval_reason() -> None:
    from pydantic import ValidationError

    from openresearch.contracts.research import ResearchPlanStep

    with pytest.raises(ValidationError):
        ResearchPlanStep(
            title="Download a public GEO dataset",
            objective="Retrieve a specified public GEO Series Matrix.",
            method="Download the selected accession into the private workspace.",
            execution_operation="geo_series_matrix_download",
            approval_required=True,
        )


def test_pending_approval_prevents_execution_and_rejection_cancels_run(tmp_path) -> None:
    store = SQLiteExecutionStore(tmp_path / "execution.sqlite3")
    run = store.create_run(make_run_input())
    gated = run.steps[0]

    try:
        store.start_step(run.run_id, gated.step_id)
    except WorkflowConflictError as exc:
        assert "pending approval" in str(exc)
    else:
        raise AssertionError("A step with pending approval must not start")

    rejected = store.decide_approval(
        run.run_id,
        gated.step_id,
        ApprovalRequest(
            decision="reject",
            rationale="Do not use the external service for this investigation.",
        ),
    )
    assert rejected.status == "cancelled"
    assert rejected.steps[0].status == "skipped"

    try:
        store.start_step(run.run_id, run.steps[1].step_id)
    except WorkflowConflictError:
        pass
    else:
        raise AssertionError("A cancelled run must not execute")


def test_running_step_failure_is_preserved_in_history(tmp_path) -> None:
    store = SQLiteExecutionStore(tmp_path / "execution.sqlite3")
    run_input = make_run_input()
    plan = run_input.plan.model_copy(
        update={"steps": [run_input.plan.steps[1].model_copy(update={"approval_required": False})]}
    )
    run = store.create_run(run_input.model_copy(update={"plan": plan}))
    step = run.steps[0]
    store.start_step(run.run_id, step.step_id)
    failed = store.fail_step(run.run_id, step.step_id, "The scientific dependency is missing.")

    assert failed.status == "failed"
    assert failed.steps[0].error_message == "The scientific dependency is missing."
    assert store.list_events(run.run_id)[-1].event_type == "step_failed"


def test_conversation_messages_are_persisted_and_bounded(tmp_path) -> None:
    database = tmp_path / "execution.sqlite3"
    store = SQLiteExecutionStore(database)
    conversation = store.create_conversation(ConversationCreate(title="OSMR research discussion"))
    store.add_message(conversation.conversation_id, "user", "What evidence do we need?")
    store.add_message(
        conversation.conversation_id,
        "assistant",
        "Start with the question scope and an explicit literature search strategy.",
    )
    store.add_message(
        conversation.conversation_id,
        "user",
        "Should we assume that OSMR is causal?",
        modality="voice_transcription",
    )

    reopened = SQLiteExecutionStore(database)
    messages = reopened.list_messages(conversation.conversation_id)
    assert [message.role for message in messages] == ["user", "assistant", "user"]
    assert messages[-1].modality == "voice_transcription"
    assert reopened.list_chat_messages_for_model(conversation.conversation_id, limit=2)[0] == {
        "role": "assistant",
        "content": "Start with the question scope and an explicit literature search strategy.",
    }
