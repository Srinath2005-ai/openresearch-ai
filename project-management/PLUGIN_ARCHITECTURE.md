# OpenResearch AI Plugin Architecture

**Status:** Adopted implementation contract v1.0  
**Date:** 2026-11-29  
**Applies to:** Core platform, built-in plugins, and future third-party extensions  
**Parent architecture:** [System Architecture](ARCHITECTURE.md)  
**Delivery roadmap:** [Integration Plan](INTEGRATION_PLAN.md)

## 1. Decision and product intent

OpenResearch AI will use a **plugin-based modular monolith**.

The platform remains one deployable FastAPI application with a React/TypeScript frontend. Research capabilities are delivered as independently packaged, versioned plugins that register through stable core interfaces. Plugins are not separate microservices by default.

This gives us independent feature development and optional feature enablement without paying the operational cost of a distributed system. A plugin may later be extracted into a worker or service when measured scaling, isolation, or deployment needs justify it.

The product is a hybrid open-source platform:
- The **open-source core** provides workspaces, identity and authorization foundations, project context, model gateway, orchestration, tool registry, provenance, approvals, plugin management, and common APIs.
- **Built-in and community plugins** add research capabilities such as voice, literature, transcriptomics, protein analysis, docking, and reporting.
- An optional **hosted service** may provide managed deployment, storage, collaboration, institutional controls, and managed compute. Hosted services must not be required to use the open-source core.

The first research domain is biomedical research. Domain packs extend the common research/evidence model; the platform core must not hard-code biomedical assumptions.

## 2. Architectural principles

1. **Core owns policy; plugins own capabilities.** Authentication, workspace/project authorization, model/data policy, approval enforcement, audit events, and artifact ownership are core responsibilities.
2. **One modular monolith first.** A plugin is a module with explicit contracts, not automatically a new network service or process.
3. **Stable contracts before parallel coding.** Every workstream implements this document and the shared API/type contracts. No team invents a separate plugin system.
4. **Reuse existing implementations.** Wrap and expose existing backend capabilities before replacing them. Do not duplicate a working adapter just to make it look like a plugin.
5. **Typed, bounded tools only.** Models may request registered tools with validated inputs. They may not provide shell commands, SQL, Python source, arbitrary URLs, or filesystem paths for execution.
6. **No hidden side effects.** Consequential, expensive, destructive, external-transfer, or scientifically consequential operations require explicit policy checks and approvals.
7. **Provenance is mandatory.** Every scientific result and artifact records inputs, tool/plugin version, parameters, timestamps, source identifiers, and checksums where applicable.
8. **Safe failure.** An unavailable, disabled, incompatible, or failed plugin must not crash the core workspace. Failure state must be visible and logged.
9. **Local-first and portable.** Configuration is environment-driven; paths and model endpoints are configurable. The same application should migrate from the current development machine to a WSL2/Linux deployment on the future Windows/i9 machine.
10. **No untrusted runtime code.** Users cannot upload Python files or arbitrary bundles and have them imported or executed. Initial plugins are trusted, reviewed, installed code.

## 3. System boundary

The platform core provides:

- Identity, authentication, workspace and project authorization.
- Project-scoped conversations, research runs, evidence, approvals, and artifacts.
- Provider-neutral model gateway and project data-policy enforcement.
- Research task orchestration and durable task state.
- Typed tool registry and approval lifecycle.
- Plugin discovery, compatibility validation, activation, configuration, and health.
- Shared HTTP contracts, frontend design system, navigation shell, and audit events.
- Common source/evidence/provenance schemas.

Plugins provide:

- Feature-specific UI components and navigation contributions.
- Feature-specific API routers and service adapters.
- Typed tools that can be called by the orchestrator.
- Plugin-specific configuration and validation.
- Plugin-specific tests, documentation, and migrations.
- Feature-specific result types and artifact renderers.

Plugins must not implement their own authentication, access-control policy, model provider routing, project ownership checks, approval engine, or independent evidence/artifact stores. They call core services for those concerns.

### Logical layout

```text
React application
  ├── Platform shell (identity, workspace, projects, navigation)
  ├── Core pages (chat, research runs, plugin manager)
  └── Compiled frontend plugin registry
       ├── Voice UI
       ├── Literature UI
       ├── Docking UI
       ├── Transcriptomics UI
       └── Reporting UI
                 |
             FastAPI
  ├── Identity and project authorization
  ├── Conversation service
  ├── Model Gateway
  ├── Research orchestrator
  ├── Approval and audit services
  ├── Plugin manager and typed tool registry
  └── Plugin routers and services
       ├── Voice
       ├── Literature
       ├── Molecular docking
       ├── Transcriptomics
       ├── Protein analysis
       └── Report generation
                 |
      Project-scoped database and artifact storage
```

## 4. Plugin categories

### 4.1 Platform plugins

Platform plugins add cross-cutting product capabilities but still use core identity, policy, and storage. Voice is an example.

### 4.2 Research capability plugins

These expose a domain or method capability as UI, API operations, and typed orchestrator tools. Examples include literature search, transcriptomics, protein structure analysis, and molecular docking.

### 4.3 Domain packs

A domain pack contributes controlled vocabularies, study-design metadata, schemas, extraction guidance, tool groupings, and validation rules for a scientific discipline. A domain pack is not allowed to weaken common provenance, permissions, data policy, or approval rules.

### 4.4 Hosted-service integrations

Managed storage, institution-level administration, billing, and managed compute are optional hosted-service integrations. They must not be required by local/self-hosted installations.

## 5. Canonical plugin package layout

The initial built-in plugin layout is:

```text
src/openresearch/plugins/
  __init__.py
  api.py                 # stable plugin protocols and registrar
  manifest.py            # manifest validation
  registry.py            # discovery, compatibility and lifecycle
  context.py             # restricted PluginContext
  errors.py
  builtin/
    voice/
      plugin.yaml
      plugin.py
      routes.py
      tools.py
      config.py
      tests/
    molecular_docking/
      plugin.yaml
      plugin.py
      routes.py
      tools.py
      config.py
      tests/
    literature_search/
    transcriptomics/
    protein_analysis/
    report_generation/

frontend/src/plugins/
  registry.ts            # compile-time allowlisted plugin catalog
  types.ts               # shared frontend plugin interfaces
  slots.ts               # supported extension slots
  voice/
    index.tsx
    api.ts
    components/
    tests/
  molecular-docking/
    index.tsx
    api.ts
    components/
    tests/
  literature/
  transcriptomics/
  protein-analysis/
  reports/

plugins/                  # optional future distributable plugin packages
  README.md
```

The existing modules under `src/openresearch/voice`, `docking`, `literature`, `datasets`, `omics`, `structure`, and `reports` remain the underlying domain implementations during the migration. A plugin wraps these implementations; it does not copy them. Files in the current API app may continue to host routes temporarily, but new plugin work must move toward plugin-owned routers registered via the core registrar. Shared core files are edited only by the integration workstream.

## 6. Manifest contract

Every plugin MUST provide a `plugin.yaml` manifest. The manifest is metadata and compatibility declaration; it is not a security boundary and does not replace server-side validation.

Example:

```yaml
manifest_version: 1
id: openresearch.voice
name: Voice
version: 1.0.0
api_version: 1
description: Turn-based speech input and assistant speech output.
kind: platform
core_compatibility: ">=0.2.0 <1.0.0"

backend:
  entrypoint: plugin:register

frontend:
  entrypoint: frontend/src/plugins/voice/index.tsx
  navigation:
    label: Voice
    icon: mic
    slot: project-tools

capabilities:
  - voice.transcription
  - voice.synthesis

permissions:
  - microphone.capture
  - conversation.read
  - conversation.write

dependencies: []

configuration:
  schema: config.py:VoicePluginConfig

resources:
  cpu_class: light
  memory_mb: 512
  network: provider_required
  max_execution_seconds: 120

data_handling:
  data_classes:
    - conversation_text
    - audio_recording
  external_destinations:
    - configured_speech_provider

enabled_by_default: false
```

### Required manifest fields

- `manifest_version`: schema version for this document format.
- `id`: stable reverse-DNS identifier, e.g. `openresearch.voice`.
- `name`, `version`, `description`: human-readable metadata; `version` uses semantic versioning.
- `api_version`: plugin-to-core API contract version.
- `core_compatibility`: supported core version range.
- `kind`: `platform`, `research_capability`, or `domain_pack`.
- `backend.entrypoint`: trusted Python registration module/function.
- `frontend.entrypoint`: static frontend catalog key/path; never dynamically evaluated code.
- `capabilities`: feature identifiers exposed by the plugin.
- `permissions`: capabilities the plugin must be granted to perform.
- `dependencies`: exact plugin IDs and supported version ranges where dependencies exist.
- `configuration.schema`: validated configuration schema.
- `resources`: declared CPU/memory/time/network needs.
- `data_handling`: data classes accessed and external destinations.
- `enabled_by_default`: initial activation preference for trusted built-ins only.

Manifests must reject unknown required fields, duplicate plugin IDs, invalid identifiers, unsupported API versions, dependency cycles, incompatible versions, and undeclared capabilities. The registry must not trust manifest permission declarations as authorization; a manifest may request permissions, but core policy decides whether to grant them.

## 7. Backend plugin interface

A backend plugin exports a registration function:

```python
def register(registrar: PluginRegistrar) -> None:
    registrar.register_router(router, prefix="/voice")
    registrar.register_capability("voice.transcription")
    registrar.register_tool(transcribe_tool)
    registrar.register_health_check(check_voice_provider)
```

The exact Python types and implementation are created by the core plugin-framework workstream. The interface MUST provide these concepts:

### PluginRegistrar

- `register_router(router, prefix)`: register an API router beneath the plugin namespace.
- `register_tool(tool_definition, handler)`: register a typed tool.
- `register_capability(capability_id)`: declare a capability that can be queried by the UI and orchestrator.
- `register_health_check(check)`: expose non-sensitive readiness information.
- `register_migration(migration)`: register namespaced, versioned database migrations if the plugin owns plugin-specific tables.

Registration must fail closed on duplicate IDs, invalid schemas, missing permission declarations, unsupported versions, or dependency failures. Plugins may not mutate the core FastAPI application or router registry directly.

### PluginContext

A plugin receives a restricted context with:
- Verified actor identity and role claims.
- Authorized workspace/project scope.
- Core database repositories or service interfaces scoped to that project.
- Model Gateway interface (not raw credentials).
- Artifact storage interface (opaque artifact IDs; no arbitrary path access).
- Approval service and audit logger.
- Configuration validated against the plugin's declared schema.
- Resource budget and cancellation context.

Do not expose raw database connections, secret stores, unrestricted filesystem roots, or arbitrary subprocess execution to ordinary plugins.

### API namespace

New plugin API routes use:

```text
/api/v1/plugins/{plugin_id}/...
```

The `plugin_id` is the manifest identifier, URL-encoded where required. Existing stable routes (including current voice, docking, PubMed, GEO and protein routes) remain backward-compatible during migration. The pluginization task may register existing routers behind the registry without changing their public behavior. Do not break existing API clients in the first plugin increment.

## 8. Frontend plugin interface

Frontend plugins are compiled into the React application in the initial release. No runtime remote JavaScript, `eval`, arbitrary imports from user-provided paths, or browser-side code installation is permitted.

A frontend plugin exports metadata and UI contributions using a typed interface defined in `frontend/src/plugins/types.ts`.

Supported contributions:

- Navigation item in an approved slot.
- Project overview panel.
- Research task configuration form.
- Task/run result renderer.
- Chat composer action (e.g. record voice).
- Message action (e.g. speak assistant answer).
- Plugin settings panel.
- Capability/readiness panel.

Initial core-owned slots:

- `sidebar.tools`
- `project.overview`
- `research.plan.configuration`
- `research.run.results`
- `chat.composer.actions`
- `message.actions`
- `settings.plugins`

Core owns navigation, routing, project selection, identity, global error states, and theme/design tokens. A plugin owns only its components and namespaced API client. Plugin UI must receive project/workspace scope from the host and must not invent or persist its own active project selection.

Frontend plugin activation is driven by the backend plugin registry and capability response, but rendering is restricted to a compile-time allowlisted catalog. A backend plugin cannot cause the browser to download and execute arbitrary code.

## 9. Tool contract and orchestrator integration

A research capability becomes orchestrator-callable only by registering a typed `ToolDefinition` with:

- Stable tool ID and semantic version.
- Owning plugin ID and plugin version.
- Human-readable name and purpose.
- JSON Schema/Pydantic input and output contracts.
- Risk class: `read_only`, `reversible_write`, `external_transfer`, `costly_compute`, or `consequential`.
- Required permissions and approved project data classes.
- Resource profile (CPU, RAM, GPU, time, storage).
- Network policy and allowed destinations, default deny.
- Approval policy and approver role.
- Timeout, retry/idempotency semantics, and cancellation behavior.
- Provenance requirements and result/artifact schema.

The model may select a registered tool ID and propose structured inputs. The core validates schema, project scope, permissions, model/data policy, budgets, and approval requirements. The core—not the plugin or model—authorizes execution.

An approval binds the exact project/run, tool ID and version, canonical parameter hash, input artifact IDs/checksums, external destination/data class, estimated resource budget, approver, decision, rationale, and expiry. Execution revalidates the approval immediately before starting. Any change to inputs, parameters, version, destination, or expiry requires a new approval.

Tool handlers must support cancellation where applicable, produce bounded structured outputs, report real progress only, and preserve partial/failure states. An exit code alone is not evidence of scientific validity.

## 10. Permissions and data policy

Plugin permissions are separate from capabilities:

- **Capability:** what the plugin can do (e.g. `voice.transcription`).
- **Permission:** what the current actor/workspace is allowed to let it do (e.g. `microphone.capture`, `project.artifact.write`, `external_service.transmit`).

Permission examples include:
- `conversation.read`, `conversation.write`
- `project.read`, `project.artifact.read`, `project.artifact.write`
- `microphone.capture`
- `external_service.transmit`
- `scientific_tool.execute`
- `research_run.create`, `research_run.approve`
- `model.local.invoke`, `model.remote.invoke` (subject to project data policy)

Every API call and tool execution must enforce the authenticated actor and authorized project scope on the server. Hiding a button or disabling a plugin in React is not authorization.

The Model Gateway continues to enforce `local_only`, `hybrid_approved`, and `cloud_allowed`. Plugin code must not call a provider directly with project data, bypass routing, or silently fall back to a disallowed provider. Voice audio/transcripts and external analysis submissions must disclose configured destinations and require policy/permission checks.

**Public multi-user deployment is blocked until authentication and object-level authorization are implemented and cross-user isolation tests pass.** The existing local prototype must not be exposed as an unrestricted public service.

## 11. Plugin lifecycle and states

The registry exposes the following states:

- `discovered`: installed code and manifest found.
- `validated`: schema, identity, versions, dependencies, and permissions checked.
- `enabled`: approved and available in the current installation/workspace.
- `disabled`: installed but not available for new tasks.
- `unavailable`: required configuration or external runtime is missing.
- `failed`: registration or health check failed.
- `incompatible`: core/plugin API version mismatch.

Lifecycle:

1. Discover trusted installed package.
2. Parse and validate manifest.
3. Check plugin ID uniqueness and compatibility.
4. Resolve dependencies.
5. Validate requested permissions and configuration.
6. Register routers, capabilities, tools, health checks, and migrations.
7. Run health checks and publish readiness state.
8. Activate only after policy and administrator/workspace settings allow it.
9. Disable by blocking new operations; do not delete previous data, artifacts, audit records, or completed results.
10. Upgrade through reviewed version changes and scoped migrations.

For local development, enablement may be controlled via a local config file or environment setting. For hosted deployments it becomes a per-installation or per-workspace database setting, subject to role authorization. Feature enablement does not mean a feature is configured or ready; readiness must be reported separately.

## 12. Installation, trust, and distribution

Initial release:

- Built-in plugins ship in the same repository and deployment.
- Plugin enable/disable controls do not download or execute new code.
- Installing third-party plugin code is an administrator/developer operation via reviewed source/package installation.
- New plugins must pass manifest, dependency, compatibility, security, and automated test checks.
- No anonymous marketplace, arbitrary ZIP/Python upload, or runtime `pip install` initiated by a browser user.

Future community ecosystem:

- Publish plugins as signed, versioned packages with provenance and source repository.
- Pin dependencies and verify package hashes/signatures.
- Review permissions, network destinations, resource limits, and data handling before installation.
- Support uninstall only when plugin-owned data has an explicit retention/export policy.
- Run third-party plugin code in constrained workers or isolated processes where its risk profile requires it.
- Establish a compatibility test suite and security disclosure process.

## 13. Configuration, persistence, and migrations

Plugin settings are validated against the plugin's schema and stored separately from secrets. Secrets belong in environment variables or a secret manager and are never returned by plugin status APIs.

Plugin-specific tables must use namespaced names and carry project/workspace ownership where applicable. Use core migration coordination; plugin migrations must be idempotent, versioned, and safe to retry. Schema changes must not silently delete research records.

The plugin registry stores at least:
- Plugin ID, installed version, manifest/API version.
- Validation and registration state.
- Activation setting and scope.
- Validated non-secret configuration.
- Last health-check state and timestamp.
- Applied migration versions.

Artifacts continue to be written through the core artifact service with opaque IDs, checksums, project scope, and provenance. Plugins do not expose absolute filesystem paths to clients.

## 14. Observability and error handling

Every plugin operation records:
- Plugin ID/version and tool ID/version.
- Actor and project/workspace scope.
- Operation/task/run ID.
- Policy and permission decision.
- Start/end timestamps and duration.
- Resource use where available.
- Status: queued/running/completed/failed/cancelled/needs_input.
- Error category and a bounded, redacted detail.
- Artifact/source IDs and provenance references.

Do not log audio, access tokens, API keys, raw private paper uploads, full prompts, or sensitive file contents by default. Plugin health responses reveal readiness and actionable configuration hints, not secrets or internal stack traces.

## 15. Built-in plugin integration map

The current repository already contains domain implementations. Plugin work should expose these existing capabilities and preserve their safety checks.

| Plugin ID | Reuse existing implementation | Initial UI contribution | Initial scope and limitations |
|---|---|---|---|
| `openresearch.voice` | `src/openresearch/voice/OpenAICompatibleVoice`; current transcription and speech endpoints | Record, transcribe, send, speak, stop playback | Turn-based voice; configured OpenAI-compatible audio provider; disclose audio destination; no full-duplex promise |
| `openresearch.molecular-docking` | `src/openresearch/docking/AutoDockVinaDockerExecutor`; approval-gated Vina endpoint | PDBQT upload, grid form, approval, progress/results, artifact download | Prepared PDBQT required; Docker + digest-pinned image required; no receptor/ligand preparation; Vina score is not experimental affinity |
| `openresearch.literature` | Existing PubMed client and literature contracts | Search, results, source details and access state | Extend carefully to Europe PMC, Crossref, OpenAlex; preserve exact queries and retrieval/access status |
| `openresearch.transcriptomics` | Existing GEO client, inspection and DESeq2 modules | Dataset details, sample inspection, approved analysis inputs/results | Never infer sample design; raw-count and metadata validation required |
| `openresearch.protein-analysis` | Existing UniProt/AlphaFold client and structure modules | Protein lookup, sequence/structure metadata and downloads | Predicted structure must be labelled predicted; no experimental inference |
| `openresearch.report-generation` | Existing report generator and artifact workspace | Report builder, source-linked preview and export | Report must distinguish evidence, hypotheses, tool outputs, and unresolved questions |

The existing service routes are backward-compatible while the plugin registry is introduced. The first integration step should register/wrap existing routes; moving or renaming all APIs is explicitly out of scope for the first increment.

## 16. Parallel engineering workstreams and file ownership

Parallel development is allowed only after this contract and shared API types are agreed.

| Workstream/chat | Primary ownership | Must not modify |
|---|---|---|
| Core plugin framework / integration | `src/openresearch/plugins/**`, shared backend registrar, registry and core plugin endpoints | Plugin-specific UI and scientific implementations owned by feature chats |
| Frontend plugin shell | `frontend/src/plugins/types.ts`, `registry.ts`, `slots.ts`, plugin host/extension slots | `frontend/src/App.tsx` unless explicitly assigned by integration lead |
| Voice plugin | `src/openresearch/plugins/builtin/voice/**`, `frontend/src/plugins/voice/**`, voice-specific tests | Core app bootstrap, shared API client, other plugins |
| Docking plugin | `src/openresearch/plugins/builtin/molecular_docking/**`, `frontend/src/plugins/molecular-docking/**`, docking-specific tests | Core app bootstrap, shared API client, other plugins |
| Scientific plugins | Only explicitly allocated plugin folders under `src/openresearch/plugins/builtin/**` and `frontend/src/plugins/**` | Shared registry, core contracts, app bootstrap |
| QA / security | New isolated tests, test fixtures and test reports | Product code unless a bug fix is assigned through integration review |

If two workstreams need the same shared file, they must not both edit it. The integration lead owns shared contracts and makes the shared change, then communicates the exact contract to the feature workstreams.

### Git protocol for separate chats

- Use one feature branch/worktree per workstream, created from the same agreed integration base.
- Never let multiple chats edit one shared working directory.
- Preserve uncommitted user changes. Never run destructive reset/clean commands.
- Every workstream reports its exact changed files, commits, test commands/results, known gaps, and required configuration.
- Submit a pull request; do not merge into the integration branch.
- Integration checks API compatibility, plugin manifest validity, permissions, tests, UI behavior, and migration safety before merge.
- Rebase/merge only after the integration lead checks the latest base and resolves conflicts.
- Never merge code solely because an agent reports success.

The current development branch contains user-local uncommitted edits. They must be committed or safely stashed by the user before synchronizing new remote commits. Do not overwrite or assume those edits are disposable.

## 17. Definition of done for a plugin

A plugin is complete only when all applicable checks pass:

1. Valid manifest with stable ID, semantic version, and supported API version.
2. Backend registration succeeds and duplicate/incompatible registration fails safely.
3. Routes and tools are namespaced and use validated input/output schemas.
4. Permissions and project/workspace authorization are enforced server-side.
5. Model/data policy and required human approval are enforced at execution.
6. Frontend UI is registered through approved slots and respects plugin readiness.
7. Disabled/unavailable plugin does not break unrelated features.
8. Unit, contract, integration, and error-path tests pass.
9. Project isolation, data egress, artifact ownership, and cancellation tests pass where relevant.
10. Provenance, audit state, configuration, and operational limitations are documented.
11. Existing workflows and Streamlit compatibility are not unintentionally broken.

## 18. Initial implementation sequence

The first plugin implementation should stay narrow:

### Increment A — Plugin foundation

- Define typed manifest and schema validation.
- Add registry discovery and compatibility checking for built-in plugins.
- Implement a small backend registrar.
- Add a read-only plugin status API.
- Add frontend compile-time plugin registry and a small plugin host.
- Add plugin health and enablement state.
- Do not build third-party code installation or a marketplace.

### Increment B — Expose current voice and docking

- Register existing voice endpoints behind the voice plugin without changing the audio provider implementation.
- Add React recording/transcription and speak-response controls.
- Register existing approval-gated Vina execution behind the docking plugin.
- Add React PDBQT upload, grid configuration, approval state, result and artifact views.
- Preserve the current endpoints for backwards compatibility.

### Increment C — Scientific capability plugins

- Wrap PubMed/GEO/omics/UniProt/report implementations with stable plugin interfaces.
- Add more literature connectors only after the base contracts and provenance tests exist.
- Integrate capabilities into one researcher-facing workflow.

### Increment D — Third-party ecosystem

Only after authentication, authorization, plugin isolation, signing, compatibility and migration policies are tested, allow administrator-installed external plugin packages. A public plugin marketplace is a later product capability, not part of the initial sprint.

## 19. Out of scope for v1

- Runtime execution of user-uploaded plugins.
- Browser-loaded remote JavaScript.
- Arbitrary Python or shell tools.
- Plugin-created authentication or access-control systems.
- One microservice per plugin.
- Automatic plugin installation by the model.
- Plugin bypass of model/data policy or human approval.
- A universal cross-discipline scientific ontology.
- Claims that a plugin's existence or successful execution proves a scientific result.

## 20. Sprint acceptance gate

For the initial plugin architecture sprint, the minimum deliverable is:

- Backend built-in plugin discovery and manifest validation.
- Read-only plugin list/status API.
- Core-controlled enable/disable state for trusted built-ins.
- React plugin registry and at least one working extension slot.
- Voice and docking surfaced as separate plugins reusing the existing backend.
- Plugin contract tests and frontend build/tests.
- No regression in project isolation or existing chat behavior.

This is a plugin foundation, not yet a secure third-party marketplace or proof of public multi-user readiness.
