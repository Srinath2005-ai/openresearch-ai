# OpenResearch AI — Workstream 06 QA and Security Report

**Date:** 2026-11-29  
**Branch:** test/plugin-integration-qa  
**Inspected branch HEAD before QA commit:** 2fa41d33466ec4f7ada4345844ef7f97fb33a5aa  
**Scope:** Independent review of the implementation present on the assigned branch. No product implementation was changed.

## Executive assessment

**Release decision: NOT PUBLIC-READY.** The current FastAPI routes do not authenticate requests or enforce object-level workspace/project authorization. The identity store and role-check helper are foundations only; they are not connected to the API, and the research/conversation/run/artifact stores have not been migrated to workspace-scoped ownership. This is a critical security blocker, not a documentation-only limitation.

The highest-priority functional regression risk is stale frontend conversation data after switching projects. The existing React view guards its conversation-history loading effect with a request sequence, but its message refresh and streaming callbacks do not use that sequence. A response for the previous conversation can therefore write into the currently visible message state. This matches the previously reported Alzheimer's-history/OSMR contamination scenario.

## Findings by assigned test area

| Area | Observed implementation | QA result |
|---|---|---|
| Research-case and conversation isolation | Backend loads chat messages by conversation ID and builds research context from the conversation's research_id. SQLite tables have no workspace/owner scope. | Backend case/conversation separation has a regression test. Multi-user isolation is not implemented. |
| Stale frontend requests | App.tsx sequence-checks the conversation-list/history-loading effect. refreshMessages() and the stream token callback write state without checking the active request sequence. | High-priority regression. Static Node test added; it is expected to fail against the current source. |
| Unauthorized resource access | FastAPI routes do not use an authentication dependency/middleware or require_workspace_permission. List/detail/approval/voice/artifact operations are reachable without a verified principal. | Critical blocker. Negative tests added and expected to fail until identity and resource authorization are integrated. |
| Plugin manifest and lifecycle | src/openresearch/plugins contains only README.md. There is no manifest loader, registry, registrar, lifecycle state machine, status API, or built-in plugin implementation on this branch. | Not implemented; no interface-specific tests were invented. |
| Plugin permissions and input validation | No plugin runtime/registration surface exists to exercise. Existing non-plugin scientific endpoints use Pydantic validation and bounded input handling in several paths. | Plugin permission testing blocked by absent framework. Existing endpoint validation is only partial coverage. |
| Approval binding | SQLiteExecutionStore binds a step to an execution_operation name and rejects a pending approval. It does not bind approval to tool version, canonical input/parameter hash, input artifact IDs/checksums, destination, expiry, or verified approver identity. Input manifest is initialized to an empty object. | High-priority approval-integrity gap. Operation-name matching is not equivalent to exact approval binding. |
| Model/data policy | Model gateway filters candidates by task and local_only/hybrid_approved/cloud_allowed policy, and rechecks eligibility before fallback. Existing tests cover local-only cloud denial, local failure without cloud fallback, and hybrid provider allowlisting. Case policy is loaded from persisted case data. | Strongest area observed; existing unit tests are relevant. Full app-level egress testing remains limited by absent API identity and hosted policy controls. |
| Voice | Transcription/speech routes report unavailable provider and surface adapter failures, and input contracts have bounds. There is no authenticated principal or microphone/voice permission check on the API. React App.tsx has no voice controls in this branch. | API upstream failure and request-validation tests added; permission/auth negative test added and expected to fail. UI permission-denial/browser tests are not currently possible. |
| Docking | DockingRequest validates PDBQT filenames and bounded grid/resource parameters. Vina requires a digest-pinned image and uses Docker with no network, read-only root, dropped capabilities, and resource limits. Route checks approval before execution, and artifacts store checksums/provenance. | Approval-denial and artifact provenance integration tests added. Exact approval-to-parameter/input binding remains absent. |
| Frontend rendering/errors/project switching | App.tsx has loading, empty, API error, stream error, and cancellation UI paths. No frontend test framework or component tests are configured. | Static project-switch test added; no DOM/browser rendering test exists. Build/typecheck not run in this execution environment. |

## Confirmed security and correctness blockers

### Q1 — Critical: no verified identity or object-level authorization at the API boundary

The app factory and route declarations in src/openresearch/api/app.py do not establish an authenticated principal. Routes for research cases, conversations, messages, runs, approvals, event logs, artifacts, voice, and scientific operations do not invoke require_workspace_permission or any equivalent project-scope guard.

The repository does contain AuthenticatedPrincipal, VerifiedExternalIdentity, SQLiteIdentityStore, and require_workspace_permission. However:
- VerifiedExternalIdentity explicitly requires a trusted adapter to verify identity claims.
- SQLiteIdentityStore explicitly says it is not an authentication provider and research stores remain single-user.
- Execution/evidence records are not keyed by workspace/user.
- Possession of a conversation, run, or artifact identifier is enough to reach routes in the current local API.

**Impact:** another user or network client able to reach the API can read or mutate research records, approve workflows, call configured voice providers, or download artifacts. Keep the service bound to localhost. Do not deploy publicly or label the product multi-user ready.

### Q2 — High: stale React request can cross project boundary

The project-switch history effect uses requestSequence, but handleSend's streaming callback and refreshMessages() do not check whether the request still belongs to the active project/conversation. chooseCase() aborts the stream, but cancellation is best-effort and does not guarantee that already-resolved callbacks or the post-request history refresh cannot run.

**Impact:** old conversation content or tokens can be displayed in a newly selected project. Add a current-request guard before every stream/history state update and guard cleanup so an old request cannot clear state owned by a newer request. The regression scenario in the added frontend test encodes a sequence-token guard contract.

### Q3 — High: approvals are not bound to exact execution inputs

The approval path persists a decision/rationale against a step. start_step() verifies the persisted operation identifier and approved state, but no immutable approval manifest is created or compared at execution. The current run creation initializes input_manifest_json to {}. The approved step therefore does not prove that the user approved a particular tool version, uploaded file checksums, grid/analysis parameters, or external destination.

**Impact:** a researcher can approve an operation in general and later submit different execution inputs under that approved step. The architecture requires an exact tool/version/parameters/input binding and immediate revalidation. Integration lead must close this before consequential scientific execution is exposed.

### Q4 — High: plugin system not present on the inspected branch

Only a README exists under src/openresearch/plugins. Plugin manifests, validation, duplicate/dependency/API compatibility checking, registry lifecycle, permissions, registrar, health/status endpoint, and frontend static plugin registry are absent. QA cannot validate a plugin lifecycle or permission implementation that does not exist. Do not treat plugin directories or architecture documentation as implementation.

## Existing positive controls (not a release sign-off)

- Workspace role permissions are deterministic and have unit tests for owner/admin/researcher/viewer and inactive/foreign memberships.
- Model gateway candidate selection and fallback are policy filtered. Existing tests specifically ensure cloud providers are not called under local_only after local-provider failure.
- Docking executor uses a pinned image digest, shell=False, no container network, a read-only root, dropped capabilities, and CPU/memory/PID bounds.
- ArtifactWorkspace restricts resolved paths to its root and records SHA-256 metadata.
- Voice API distinguishes unconfigured provider and upstream errors.

These controls do not compensate for the absent API identity boundary or missing approval input binding.

## QA-owned files added by this workstream

- tests/integration/test_conversation_case_isolation.py — backend regression for Alzheimer's versus OSMR case and conversation history.
- tests/integration/test_docking_approval_provenance.py — approval denial, an intentionally failing unbound-parameter approval test, Vina input validation, and artifact provenance.
- tests/security/test_api_authorization.py — negative authentication/authorization tests. These are intentionally failing against the current unauthenticated API until the integration lead implements and wires authorization.
- tests/integration/test_voice_api_errors.py — configured-provider failure and request-validation behavior.
- frontend/src/tests/project-switching.test.mjs — dependency-free Node source-contract tests for stale history/stream callbacks.
- project-management/progress/qa/2026-11-29-plugin-integration-qa.md — this report.

No product implementation, shared contract, or product configuration was changed.

## Commands and execution status

This agent session had no repository checkout mounted in the execution container. A direct Git clone attempt was blocked because the container could not resolve github.com. Repository source was inspected through the connected GitHub repository interface. Consequently, the commands below were **not run locally** and must not be interpreted as passing:

| Command | Result |
|---|---|
| uv sync --extra dev | NOT RUN — no local checkout; dependency installation not attempted |
| uv run pytest | NOT RUN — no local checkout |
| uv run pytest tests/integration/test_conversation_case_isolation.py tests/integration/test_docking_approval_provenance.py tests/integration/test_voice_api_errors.py tests/security/test_api_authorization.py | NOT RUN — no local checkout |
| uv run ruff check . | NOT RUN — no local checkout |
| uv run ruff format --check . | NOT RUN — no local checkout |
| cd frontend && npm install && npm run typecheck && npm run build | NOT RUN — no local checkout |
| node --test frontend/src/tests/project-switching.test.mjs | NOT RUN — no local checkout |

The repository's current CI workflow triggers on pushes to main and pull requests targeting main; it does not run for an ordinary push to this feature branch. No CI run is claimed here.

## Required integration actions

1. Implement verified authentication and reject unauthenticated requests on all protected endpoints.
2. Migrate every research-owned record and artifact to workspace/project scope; enforce object authorization in each service and download path.
3. Bind approval to authenticated approver, exact tool/plugin version, canonical parameters, input artifact IDs/checksums, destination, and expiry; compare again at execution.
4. Guard all frontend async updates, stream callbacks, and cleanup with a request generation/current conversation identity. Run the regression in a browser-level test harness.
5. Implement the agreed plugin manifest/registry/registrar/lifecycle contracts before adding plugin lifecycle QA.
6. Add frontend component/browser test infrastructure and test voice permission denial, recording lifecycle, project switching, unmount, and API failures.

## Release disposition

**BLOCKED. Not public-ready.** Keep the current app localhost-only until verified authentication, object-level authorization, workspace-scoped persistence, exact approval binding, and the cross-project frontend regression are fixed and independently re-tested.
