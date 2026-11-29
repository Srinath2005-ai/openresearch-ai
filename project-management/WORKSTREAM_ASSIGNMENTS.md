# OpenResearch AI Parallel Workstream Assignments

**Status:** Ready for workstream kickoff  
**Date:** 2026-11-29  
**Integration base:** `feat/hybrid-supervised-multiuser-architecture`  
**Required contract:** [PLUGIN_ARCHITECTURE.md](PLUGIN_ARCHITECTURE.md)

This document assigns bounded work to separate engineering chats/agents. The goal is parallel implementation without parallel edits to shared files.

## 1. Rules for every workstream

Before editing:

1. Read `README.md`, `project-management/ARCHITECTURE.md`, `project-management/INTEGRATION_PLAN.md`, and `project-management/PLUGIN_ARCHITECTURE.md`.
2. Inspect the current branch and working tree. Do not assume the repository is clean.
3. Work on the branch assigned below, created from the agreed integration base.
4. Do not reset, clean, force-push, overwrite, or discard user changes.
5. Do not edit files owned by another workstream.
6. Do not change shared API contracts or shared plugin interfaces unilaterally. Propose the change to the integration lead.
7. Reuse current domain implementations and routes. Avoid duplicate business logic.
8. Add focused tests and run all relevant checks.
9. Do not merge your branch. Submit commits and a pull request for integration review.

**Repository coordination:** Each chat must use its own Git branch and ideally its own Git worktree. Never have several agents edit one shared local directory. If a new chat cannot access the GitHub repository directly, it must provide a patch or commit for the user to apply; it must not claim it changed the repository.

## 2. Shared starter instruction

Copy this instruction into every engineering chat, followed by that chat's dedicated assignment:

```text
You are an independent engineering workstream for OpenResearch AI.

Read the repository README.md, project-management/ARCHITECTURE.md,
project-management/INTEGRATION_PLAN.md, and project-management/PLUGIN_ARCHITECTURE.md
before implementing anything.

Follow the plugin architecture contract exactly. Work only on your assigned branch
and owned paths. Preserve all existing user changes. Never run destructive Git
commands, never reset/clean the working tree, and never merge into the integration
branch.

Reuse existing domain implementations and stable API routes. Do not duplicate existing
business logic. Do not invent shared interfaces: use the documented plugin manifest,
registrar, tool, context, and frontend extension-slot contracts. If an interface is
not yet implemented, create only a narrow adapter against the agreed contract and
document the dependency.

Every feature must include tests, configuration documentation, error/loading states,
provenance where scientific outputs are involved, and honest limitations. Keep model
execution behind the core Model Gateway. Never bypass project authorization, model/data
policy, or approval requirements.

Before finishing, report:
- branch and commit SHA(s);
- exact changed files;
- tests and commands run, with actual results;
- environment/configuration required;
- known gaps and integration dependencies;
- any proposed shared-contract changes.

Do not merge. Submit the work for integration review.
```

## 3. Workstream 01 — Core plugin framework

**Branch:** `feat/plugin-core-framework`  
**Priority:** P0  
**Owner:** Backend/plugin platform  
**Owned paths:**
- `src/openresearch/plugins/**`
- New backend tests dedicated to plugin registry/manifest/lifecycle
- A narrowly scoped plugin status endpoint integrated by the core owner

**Do not own:** `frontend/**`, voice/docking domain implementation, broad edits to `src/openresearch/api/app.py` beyond the integration hook agreed with the integration lead.

**Assignment:**

```text
Implement Increment A of PLUGIN_ARCHITECTURE.md.

Build a minimal built-in plugin framework:
1. typed manifest model and YAML manifest loading;
2. validation of IDs, versions, API compatibility, dependencies and duplicate IDs;
3. PluginRegistry with explicit discovered/validated/enabled/disabled/unavailable/failed/incompatible states;
4. narrow PluginRegistrar for routers, capabilities, tools and health checks;
5. restricted PluginContext interface;
6. read-only API returning installed plugin metadata, activation state and readiness;
7. trusted built-in enable/disable configuration for the local single-user prototype;
8. unit and contract tests for valid/invalid manifests, duplicate IDs, dependency failures,
   incompatible API versions, disabled plugins and registration failures.

Do not implement third-party runtime package installation, marketplace, arbitrary imports,
or user-uploaded code execution. Do not build a second orchestrator. Reuse existing tool
and approval infrastructure where possible.

Do not duplicate existing voice, docking, literature or omics services. Create registration
adapters only after reviewing current backend APIs. Keep changes small and tell the
integration lead exactly what hook the FastAPI app must call.
```

## 4. Workstream 02 — React plugin shell

**Branch:** `feat/react-plugin-shell`  
**Priority:** P0  
**Owner:** Frontend platform  
**Owned paths:**
- `frontend/src/plugins/types.ts`
- `frontend/src/plugins/registry.ts`
- `frontend/src/plugins/slots.ts`
- New plugin host/slot components under `frontend/src/components/plugins/**`
- Frontend tests for registry and slot rendering

**Do not own:** `frontend/src/App.tsx`, `frontend/src/api.ts`, shared global styles, feature plugin component folders, backend code. Request integration changes to App/API/types through the integration lead.

**Assignment:**

```text
Implement the React plugin host described in PLUGIN_ARCHITECTURE.md.

Build:
1. typed FrontendPlugin and PluginContribution interfaces;
2. compile-time allowlisted registry (static imports only; no eval, remote JavaScript,
   runtime import from user-controlled paths, or arbitrary bundles);
3. approved extension slots: sidebar.tools, project.overview,
   research.plan.configuration, research.run.results,
   chat.composer.actions, message.actions, settings.plugins;
4. PluginHost/PluginSlot components that render only plugins reported as installed,
   enabled, compatible and ready by the backend;
5. graceful loading, empty, disabled, unavailable and failed states;
6. registry and rendering tests using small sample plugins.

Do not edit App.tsx or shared api.ts. Instead document the precise minimal integration
props/hooks the core application must provide. Do not hard-code plugin status independent
of backend status. Plugins receive the active project scope from the host, never maintain
a competing active project state.
```

## 5. Workstream 03 — Voice plugin

**Branch:** `feat/voice-plugin`  
**Priority:** P1  
**Owner:** Voice feature  
**Owned paths:**
- `src/openresearch/plugins/builtin/voice/**` (only after the core registrar contract is available; otherwise write an adapter proposal and do not invent the registrar)
- `frontend/src/plugins/voice/**`
- Voice-specific tests and documentation

**Do not own:** `src/openresearch/api/app.py`, shared contracts, `frontend/src/App.tsx`, `frontend/src/api.ts`, registry/slot files, or the existing voice adapter implementation unless a defect is specifically assigned.

**Assignment:**

```text
Implement the voice capability as a plugin while reusing the current backend:
- src/openresearch/voice/openai_compatible.py
- POST /api/v1/voice/transcriptions
- POST /api/v1/voice/speech

Build a turn-based UX: record audio, preview/retake, submit for transcription,
show editable transcript, send it through the current project conversation, and optionally
play the assistant response with stop/replay controls.

Requirements:
1. Use browser MediaRecorder with supported-format detection and graceful permission errors.
2. Enforce recording duration/file size limits in the UI; backend limits remain authoritative.
3. Handle unavailable speech configuration (503) without disabling text chat.
4. Show that audio and/or transcript is sent to the configured speech provider.
5. Prevent voice requests or late responses from crossing active project/conversation scope.
6. Do not store raw recordings unless explicitly required and authorized.
7. Do not claim continuous/full-duplex voice; v1 is record -> transcribe -> send -> optionally speak.
8. Add tests for permission denial, unsupported browser, empty audio, API error, transcript editing,
   cancellation/unmount and playback failure.

Do not modify shared app/api files. Deliver a self-contained voice frontend component and a typed
feature API adapter using the existing route contract. Document the minimal host integration.
```

## 6. Workstream 04 — Molecular docking plugin

**Branch:** `feat/docking-plugin`  
**Priority:** P1  
**Owner:** Docking feature  
**Owned paths:**
- `src/openresearch/plugins/builtin/molecular_docking/**` (adapter only after registrar contract is ready)
- `frontend/src/plugins/molecular-docking/**`
- Docking-specific tests and documentation

**Do not own:** core `app.py` route, Vina executor, shared run/approval contracts, `frontend/src/App.tsx`, `frontend/src/api.ts`, registry/slot files.

**Assignment:**

```text
Expose existing approval-gated AutoDock Vina functionality as a plugin. Reuse:
- src/openresearch/docking/vina.py
- src/openresearch/contracts/docking.py
- existing /api/v1/research/runs/{run_id}/steps/{step_id}/docking/vina route
- existing run, step-approval and artifact APIs

Build UI for:
1. project/run/step context;
2. receptor and ligand PDBQT upload with validation and input preview metadata;
3. justification and binding-box center/size;
4. exhaustiveness, modes, CPU count and bounded timeout controls;
5. exact plan/step approval state before execution;
6. real running/success/failure status (no fabricated progress);
7. best Vina score, pose and log artifact references, downloads and provenance display.

Preserve backend requirements: Docker runtime, SHA-256-pinned image, prepared distinct PDBQT files,
resource limits, network-isolated execution, and approved step. Do not build receptor/ligand
preparation or binding-site prediction in this task. Explain that the score is not measured
binding affinity, experimental target engagement or proof of efficacy.

Add tests for invalid file extension, equal input files, missing Docker/configuration, approval
not granted, API failure, successful artifact rendering and cancellation/navigation. Do not
weaken Vina execution isolation or approval checks.
```

## 7. Workstream 05 — Scientific capability plugins

**Branch:** `feat/science-plugins`  
**Priority:** P1  
**Owner:** Literature, transcriptomics, protein analysis and report UI adapters  
**Owned paths:** Only allocated plugin folders under:
- `src/openresearch/plugins/builtin/literature_search/**`
- `src/openresearch/plugins/builtin/transcriptomics/**`
- `src/openresearch/plugins/builtin/protein_analysis/**`
- `src/openresearch/plugins/builtin/report_generation/**`
- corresponding owned folders under `frontend/src/plugins/**`

**Do not own:** shared API contracts, plugin registry, App.tsx, shared api.ts, existing domain services, database schema, model gateway.

**Assignment:**

```text
Expose existing biomedical capabilities as independent research plugins. Reuse current services:
- PubMed client and literature contracts;
- GEO search/download/inspection;
- differential expression and pathway analysis;
- UniProt and AlphaFold retrieval;
- existing report generator and artifact workspace.

For each plugin, deliver only a coherent first vertical slice:
- manifest and registration adapter against the agreed contract;
- typed frontend component and namespaced API adapter;
- honest loading, empty, unavailable and failure states;
- source IDs/accession IDs, retrieval time, input/output artifact IDs and provenance where applicable;
- tests for contracts and key behavior.

Do not duplicate scientific algorithms or move existing route implementations in this sprint.
Do not invent full-text access, scientific results, experimental validation, or data quality.
Distinguish metadata, abstract, full-text, predicted structure and executed analysis states.
For transcriptomics, require validated sample metadata and appropriate raw inputs before analysis.
For reports, preserve source locators, uncertainty, limitations and tool-result provenance.

Coordinate exact plugin IDs and component props with the core and frontend workstreams.
```

## 8. Workstream 06 — Integration QA and security

**Branch:** `test/plugin-integration-qa`  
**Priority:** Continuous; final sprint gate  
**Owned paths:**
- New isolated tests under relevant `tests/**` and `frontend/**/tests` directories
- QA reports under `project-management/progress/qa/**`

**Do not own:** product implementation files or shared contracts unless explicitly assigned a small fix by the integration lead.

**Assignment:**

```text
Act as an independent test and security workstream for the plugin-based OpenResearch AI.

First inspect the current code and report the actual state; do not assume planned plugin
interfaces exist yet.

Add isolated tests for:
1. research-case/conversation cross-project isolation and stale frontend request behavior;
2. unauthorized project/resource access (where identity is implemented);
3. plugin manifest, compatibility, lifecycle and disabled-plugin behavior;
4. plugin API/tool input validation and permission checks;
5. approval binding to exact tool version, input and parameters;
6. model/data policy and forbidden provider fallback;
7. voice API/UI failure paths and recording permission behavior;
8. docking input, approval, Docker configuration and artifact provenance;
9. frontend rendering, loading, errors and cross-project switching.

Run the existing backend suite, Ruff, frontend typecheck/build, and relevant new tests.
Report exact commands, observed results, coverage gaps and security blockers.
Do not mark the product public-ready if authentication and object-level authorization are absent.
Do not modify core product implementation directly; file defects for the integration lead.
```

## 9. Integration order and dependencies

- **P0:** Core plugin framework and frontend host interfaces must agree on manifest fields, status payload and frontend contribution types.
- **P0:** Project/conversation isolation is a release blocker and must be fixed before any new chat/voice interaction is merged.
- **P1:** Voice and docking feature modules may build their UI against the existing API routes in parallel, then register via the core plugin framework.
- **P1:** Scientific plugins wrap existing services; they must not reimplement them.
- **P2:** QA runs continuously and independently reviews each merge.
- Integration lead owns changes to shared files such as `src/openresearch/api/app.py`, core contracts, `frontend/src/App.tsx`, `frontend/src/api.ts`, global types/styles, and plugin registry hooks.

## 10. Completion report format

Every workstream returns:

```text
WORKSTREAM:
BRANCH:
BASE COMMIT:
COMMIT(S):
CHANGED FILES:
FEATURES COMPLETED:
TESTS RUN:
TEST RESULTS:
CONFIGURATION REQUIRED:
KNOWN LIMITATIONS:
SECURITY / DATA POLICY NOTES:
INTEGRATION DEPENDENCIES:
PULL REQUEST:
```

A branch is ready for review only when its implementation is pushed, tests are run, and the completion report is filled with actual evidence. A code diff or a successful typecheck alone is not feature completion.
