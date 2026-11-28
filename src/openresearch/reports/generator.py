"""Template-based scientific report generation from stored run metadata."""

from __future__ import annotations

from datetime import UTC, datetime

from openresearch.contracts.execution import ArtifactRecord, RunEventRecord, ResearchRunRecord
from openresearch.contracts.evidence import EvidenceRecord, SourceRecord


def build_research_report(
    run: ResearchRunRecord,
    *,
    evidence: list[EvidenceRecord],
    sources: list[SourceRecord],
    events: list[RunEventRecord],
    artifacts: list[ArtifactRecord],
) -> str:
    """Build a transparent Markdown report; do not infer unsupported conclusions."""
    sources_by_id = {str(source.source_id): source for source in sources}
    lines = [
        f"# {run.title}",
        "",
        f"**Research run:** {run.run_id}",
        f"**Research case:** {run.research_id}",
        f"**Generated:** {datetime.now(UTC).isoformat()}",
        f"**Run status:** {run.status}",
        "",
        "## Research question",
        "",
        run.request.question,
        "",
        "## Scope and constraints",
        "",
        f"**Discipline:** {run.request.discipline or 'Not specified'}",
        "",
        run.request.context or "No additional background context was supplied.",
        "",
    ]
    if run.request.constraints:
        lines.extend(["**Constraints**", ""])
        lines.extend(f"- {constraint}" for constraint in run.request.constraints)
        lines.append("")
    lines.extend(["## Proposed investigation plan", "", run.plan.summary, ""])
    for index, step in enumerate(run.steps, start=1):
        lines.extend(
            [
                f"### {index}. {step.title}",
                "",
                f"**Status:** {step.status} · **Approval:** {step.approval_status}",
                "",
                f"**Objective:** {step.objective}",
                "",
                f"**Proposed method:** {step.method}",
                "",
            ]
        )
        if step.approval_reason:
            lines.extend([f"**Approval rationale:** {step.approval_reason}", ""])
        if step.error_message:
            lines.extend([f"**Execution error:** {step.error_message}", ""])
        if step.output_manifest:
            lines.extend(["**Recorded outputs**", ""])
            lines.extend(f"- {key}: {value}" for key, value in step.output_manifest.items())
            lines.append("")

    lines.extend(["## Evidence records", ""])
    if not evidence:
        lines.append("No claim-level evidence records have been curated for this case.")
    else:
        for index, item in enumerate(evidence, start=1):
            source = sources_by_id.get(str(item.source_id))
            source_title = source.title if source else str(item.source_id)
            if source:
                source_identifier = source.doi or source.pmid or str(source.url)
            else:
                source_identifier = str(item.source_id)
            lines.extend(
                [
                    f"### Evidence {index}: {item.claim_type}",
                    "",
                    item.claim_text,
                    "",
                    f"**Source:** {source_title}",
                    f"**Identifier:** {source_identifier}",
                    f"**Locator:** {item.source_locator}",
                    f"**Direction:** {item.direction}",
                    f"**Study design:** {item.study_design}",
                    f"**Assessment:** {item.assessment_level}",
                    f"**Review status:** {item.review_status}",
                    "",
                ]
            )
            if item.assessment_basis:
                lines.extend([f"**Assessment rationale:** {item.assessment_basis}", ""])
            if item.limitations:
                lines.append("**Limitations**")
                lines.extend(f"- {limitation}" for limitation in item.limitations)
                lines.append("")

    lines.extend(["## Artifacts", ""])
    if not artifacts:
        lines.append("No computational artifacts have been registered.")
    else:
        for artifact in artifacts:
            lines.append(
                f"- **{artifact.name}** ({artifact.kind}; {artifact.size_bytes} bytes; "
                f"SHA-256: {artifact.sha256}) — {artifact.relative_path}"
            )
    lines.extend(["", "## Execution and approval history", ""])
    if not events:
        lines.append("No execution events have been recorded.")
    else:
        for event in events:
            lines.append(
                f"- {event.created_at.isoformat()} — {event.event_type} "
                f"(actor: {event.actor}, step: {event.step_id or 'run'})"
            )
            if event.detail:
                for key, value in event.detail.items():
                    if key != "output_manifest":
                        lines.append(f"  - {key}: {value}")

    lines.extend(
        [
            "",
            "## Interpretation and limitations",
            "",
            "This report separates proposed methods, recorded evidence, and actual execution "
            "state. A completed computational step does not by itself establish biological "
            "causality, clinical relevance, or therapeutic efficacy. Predicted protein "
            "structures and docking scores are hypothesis-generating results, not experimental "
            "binding validation. Statistical associations do not establish causation.",
            "",
            "## Reproducibility",
            "",
            "Artifact checksums, source identifiers, step inputs/outputs, approval decisions, "
            "and execution events are recorded in the research workspace. Review all input "
            "licenses, software versions, design assumptions, and raw data processing before "
            "reusing or publishing these results.",
            "",
        ]
    )
    return "\n".join(lines)
