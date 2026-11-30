# Molecular docking frontend contribution

This directory contains a self-contained React panel and a small API/domain adapter for the existing approval-gated AutoDock Vina workflow.

## Host integration

The current branch does not contain the shared frontend plugin interfaces or approved slot host from Workstreams 01 and 02. This feature therefore exports a standalone component without defining a competing plugin registry, slot system, route, or global API client.

Example host usage:

    import { MolecularDockingPanel } from "./plugins/molecular-docking";

    <MolecularDockingPanel researchId={activeResearchId} initialRunId={activeRunId} />

The platform host supplies the active research-case ID and may supply the focused run ID. A future registry contribution should mount this component in the agreed research workflow/results slot and honour backend plugin status. It must not create a second project selector or persist a private active-project state.

## Existing API calls

- GET /api/v1/research/runs?research_id={research_id}&limit=100
- GET /api/v1/research/runs/{run_id}
- POST /api/v1/research/runs/{run_id}/steps/{step_id}/approval
- GET /api/v1/research/runs/{run_id}/artifacts
- POST /api/v1/research/runs/{run_id}/steps/{step_id}/docking/vina
- GET /api/v1/research/runs/{run_id}/artifacts/{artifact_id}/download

Execution submits multipart fields request_json, receptor_file, and ligand_file, matching the existing endpoint. The component does not add an upload endpoint or persist files before the Vina request.

## Validation and interpretation

- PDBQT filename and size checks mirror the shared request constraints: .pdbqt, non-empty, distinct files, simple filenames and no more than 100 MiB per file.
- A local preview reads at most the first 2 MiB and reports ATOM/HETATM records, residue identifiers, atom types and coordinate parsing issues. It is not a complete PDBQT chemistry validator.
- Vina parameter controls mirror the existing Pydantic bounds. The backend remains authoritative.
- The run and exact step must show approved state. The component reloads approval immediately before execution, and the backend independently checks approval.
- Docker readiness is not inferred from browser state. A backend 503 is surfaced with its detail when Docker or the SHA-256-pinned image is unavailable.
- The result view reads persisted step output and artifact records; it does not invent progress or scores. Artifact downloads use the run-scoped download endpoint and display checksums and provenance.

## Execution and cancellation semantics

The existing Vina HTTP endpoint executes synchronously. This UI aborts browser requests on component unmount or project/run navigation and ignores responses from stale selections. That does not cancel an already-started Docker process: the backend currently exposes no Vina cancellation endpoint. Reopening the research run reloads persisted status and artifacts.

## Tests

From the frontend directory, run:

    node --test src/plugins/molecular-docking/tests/*.test.mjs

The zero-dependency Node test suite covers file selection validation, preview parsing, parameter bounds, exact approval gating, multipart field compatibility, API failure and 503 handling, artifact loading and abort-signal propagation.
