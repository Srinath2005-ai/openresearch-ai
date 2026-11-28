# Integration Plan

**Status:** Draft v0.1

## Phase 0 — Repository and contracts
- Confirm repository access, branch strategy, Python baseline, and ownership.
- Agree exact shared contract schemas and error/status taxonomy.
- Add CI, formatting, linting, typing policy, and test layout.
- Select project license jointly before public release.

## Phase 1 — Vertical-slice foundations
AI platform lead:
- Provider-neutral LLM interface with a small local-model path.
- Structured research-plan output and orchestration state skeleton.
- Approval/checkpoint state transitions.

Scientific engineering lead:
- Versioned scientific tool interface and registry.
- Execution record and artifact/provenance primitives.
- Input/output validation and one deterministic, real scientific tool adapter.

Joint:
- Mock-tool orchestration integration.
- One real tool end-to-end through approval, execution, validation, provenance, and report.

## Phase 2 — OSMR benchmark
- Freeze benchmark question, inclusion criteria, source manifest, and evaluation rubric.
- Literature/evidence retrieval with precise citations.
- Reproducible transcriptomic reanalysis where data access and provenance permit.
- Protein sequence/structure analysis and confidence checks.
- Docking only after target/ligand preparation is scientifically justified and approved.
- Produce a report that includes conflicting evidence, limitations, and reproducibility artifacts.

## Phase 3 — Reliability and generality
- Security and failure-mode testing.
- Evaluate on at least two scientifically distinct research tasks before making broad claims of universality.
- Measure reproducibility, citation accuracy, tool correctness, recovery, and user approval behavior.

## Integration gate
Do not merge a cross-subsystem feature until:
1. contract compatibility is tested;
2. tests cover success and failure paths;
3. provenance is preserved;
4. security and approval requirements are satisfied;
5. documentation is updated.
