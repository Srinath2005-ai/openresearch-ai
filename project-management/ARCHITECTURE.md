# System Architecture

**Status:** Accepted target architecture v0.2  
**Last updated:** 2026-11-29  
**Decision record:** [ADR 0003](decisions/0003-hybrid-supervised-multiuser-architecture.md)

## 1. Architectural style

Start with a **modular monolith**: one deployable Python application with explicit package boundaries and shared, versioned contracts. Do not create a network service for every module. Extract a service only when measured scaling, isolation, deployment, or operational needs justify the cost. Deliver feature capabilities through the [plugin-based modular monolith contract](PLUGIN_ARCHITECTURE.md): the core owns policy and lifecycle, while built-in plugins contribute typed tools, namespaced routes, and compiled React UI.

Adopt **React + TypeScript** as the primary product frontend, built with Vite and connected to FastAPI through typed HTTP/SSE clients. Keep the existing Streamlit application running as a legacy/alternate interface until React reaches tested feature parity for current research workflows. Do not rewrite backend business logic in the browser. Use a same-origin development proxy rather than permissive cross-origin settings.

The first complete scientific domain pack is **biomedical research across diseases and study designs**. Domain-specific schemas and tools extend a common research/evidence core; OSMR remains one test case rather than an architectural constraint.

Delivery follows the adopted [nine-phase roadmap](INTEGRATION_PLAN.md). Security, evaluation, privacy, and provenance are cross-cutting from the first phase even though hosted multi-user deployment is deferred.

## 2. Logical architecture

```text
Individuals / organisation members
                 |
          React UI (primary)
                 |
              FastAPI
                 |
      Authentication + tenant scope
                 |
       +---------+----------+
       |                    |
 Conversation service   Research task service
       |                    |
       |               Orchestrator
       |                    |
       +------ Model Gateway
                    |
        Project model/data policy
                    |
       +------------+------------+
       |                         |
 Approved cloud models     Local model runtime
       |
       +--- no policy-bypassing fallback

Research task service
        |
  Plan + checkpoint state
        |
  Approval / policy gate
        |
  Typed tool registry
        |
  Isolated scientific workers
        |
  Validation + provenance
        |
  Artifact storage + evidence store
        |
  Evidence synthesis + report
```

## 3. Core modules and responsibilities

### API and identity

- FastAPI owns HTTP contracts, request validation, authentication dependencies, and streaming endpoints.
- A verified identity context supplies user ID, organisation memberships, and role claims.
- Workspace/project authorization is checked in the service layer for every resource operation.
- The API must not trust owner IDs, organisation IDs, or role names supplied by request bodies.

### Personal and organisation workspaces

Core domain objects:
- **User:** authenticated person.
- **Personal workspace:** private workspace owned by one user.
- **Organisation:** laboratory, research group, or institution.
- **Membership:** relation between user and organisation, including role and status.
- **Project:** research workspace owned by a personal workspace or organisation.
- **Conversation, run, evidence, approval, artifact:** project-scoped records.

Every project-owned row and artifact reference must carry an unambiguous project/workspace scope. The database may use globally unique IDs, but possession of an ID never grants access. Repository methods must require an authorized scope, and artifact download must repeat the authorization check before resolving a path.

Initial organisation roles:
- `owner`: organisation configuration, membership, and all organisation projects;
- `admin`: manage members and shared resources;
- `researcher`: work on permitted projects and initiate approved tasks;
- `viewer`: read permitted projects, evidence, and reports.

### Conversation service

The conversation path is optimised for responsive interaction:
1. validate identity and project access;
2. load bounded project context and recent messages;
3. classify task complexity and data sensitivity;
4. ask the Model Gateway for an approved route;
5. stream the answer as it is generated;
6. persist the turn and model-use metadata.

Conversation must not directly execute scientific tools. A request to do multi-step work creates or resumes a research task.

### Research task orchestrator

The work path is stateful and distinct from a chat completion:
1. interpret the objective and constraints;
2. create a typed, inspectable plan;
3. identify tools, data, expected outputs, risks, and resource needs;
4. apply the project policy and request approvals where needed;
5. execute registered tools only;
6. inspect and validate results against acceptance criteria;
7. retry safely, revise the plan, or request human input;
8. persist events, outputs, provenance, and unresolved work;
9. generate an evidence-linked report.

Begin with one orchestrator and specialised services. Do not create a swarm of agents as a substitute for clear tool contracts or evaluation.

### Model Gateway

All model calls pass through one provider-neutral interface. It owns:
- provider adapters for compatible cloud and local endpoints;
- task labels such as quick chat, structured planning, evidence synthesis, and embeddings;
- capability metadata and configurable routing;
- project data-policy checks before prompt/context construction and provider transmission;
- timeout, retry, quota, and cost controls;
- provider/model/route audit metadata;
- streaming text and validated structured output.

Project model/data policies:
- `local_only`: no project content is sent to remote models;
- `hybrid_approved`: selected content classes may be sent to named, approved providers;
- `cloud_allowed`: remote inference is permitted under organisation provider and retention rules.

For new projects, private uploads and restricted team content are not remotely eligible until an authorised owner explicitly enables the data class. Fallback routing must re-check policy; if no allowed provider is available, the task pauses with a clear explanation.

Use a strong hosted model for complex reasoning when permitted. Local models may handle offline, private, or low-risk tasks only when their capability is sufficient for that task. Model size or provider compatibility alone is not evidence of scientific reasoning quality.

### Knowledge and evidence

- Connectors retrieve source metadata and permitted content.
- The ingestion layer records identifiers, license/access status, retrieval time, and source checksums where applicable.
- Parsers preserve section/page/paragraph locators where possible.
- Retrieval combines keyword and semantic methods when justified.
- Claims are stored separately from generated prose and link to source passages, datasets, or actual tool outputs.
- Contradictory evidence and uncertainty are first-class records.

An abstract-only source must never be represented as a full-text paper that has been read.

### Tool registry and scientific workers

- Each tool has a stable identifier, version, typed input schema, typed output schema, risk classification, permission requirements, and resource profile.
- The model may request a registered tool by ID with validated inputs; it cannot supply executable code or shell commands.
- Workers run in constrained environments with time, memory, CPU, filesystem, and network controls.
- Network access is denied by default for scientific execution containers and enabled only for a justified adapter.
- Tool output is independently validated; process exit code alone does not prove scientific validity.

## 4. Approval and execution state

Approval is a backend invariant, not a UI decoration.

At minimum, an approval record binds:
- project and run;
- exact registered tool and tool version;
- requested action;
- canonical parameter manifest and its hash;
- input artifact IDs and checksums;
- external destination/data class where applicable;
- estimated cost/resource envelope where available;
- approver identity, decision, rationale, timestamp, and expiry.

Execution revalidates the binding immediately before starting. Any change to parameters, inputs, tool version, destination, or expiry invalidates the approval and requires a new decision.

High-impact actions requiring explicit approval include costly compute, large downloads, access to restricted data, external transfer/export, consequential external side effects, and destructive modifications. Low-risk read-only work can run only within the user's explicit task and connector policy.

Suggested task states:
`draft → awaiting_approval → ready → running → validating → completed`
with explicit `needs_input`, `failed`, `rejected`, and `cancelled` states.

Long-running work must persist state and survive API restarts. Start with the simplest worker mechanism that meets the first tested workflow; evaluate a durable workflow engine only when pause/resume, retries, and recovery require it.

## 5. Persistence and artifacts

- **SQLite:** local single-user development and tests only; not the multi-user hosted persistence solution.
- **PostgreSQL:** target relational database for authenticated multi-user deployment, migrations, indexes, and tenant-scoped transactions.
- **Artifact storage:** local private workspace during development; private object storage for hosted or distributed workers.
- **Vector search:** add pgvector only when source retrieval needs it and benchmark results justify it.
- **Task queue/workflow engine:** add only when the first reliable asynchronous workflow requires durable scheduling beyond the current request lifecycle.

All project artifacts are addressed through opaque IDs and verified project scope. Never accept an arbitrary filesystem path from the model or client. Preserve checksums, provenance, and immutable source inputs.

## 6. Fast path and work path

| Concern | Conversation fast path | Research work path |
|---|---|---|
| User intent | Ask/explain/follow up | Investigate/do/produce |
| Latency goal | First useful tokens quickly | Progress events and recoverability |
| Model use | Quick response or grounded synthesis | Planning, tool selection, evaluation, reporting |
| Execution | No scientific side effects | Registered tools under policy |
| State | Conversation turns and project snapshot | Durable task, steps, approvals, events, artifacts |
| User control | Stop generation, ask follow-up | Review plan, approve, pause, cancel, revise |

The React UI should make the mode clear while allowing the researcher to move from a chat answer into a tracked task without re-entering the question. It must display backend/model readiness, project data policy, real task state, errors, and streamed output without fabricating progress.

## 7. Security and trust boundaries

Documents, webpages, user uploads, model outputs, dataset metadata, and tool results are untrusted. Prompt injection contained in retrieved material must not override system policy.

Required controls:
- verified authentication and backend-enforced tenant access;
- project-specific model/data policy and no silent provider fallback;
- allowlisted tools and strict input/output schemas;
- approval checked at the service boundary immediately before execution;
- isolated workers with least privilege and resource limits;
- path traversal protection and tenant-scoped artifact resolution;
- secret management outside source control;
- append-only security and execution audit events;
- tests for cross-tenant access, approval mismatch, forbidden provider egress, and malformed tool output.

## 8. Deployment evolution

1. **Local development:** React/Vite, FastAPI, SQLite, local artifacts, and optional cloud/local model adapters. Streamlit remains available during the React migration.
2. **Controlled team pilot:** authenticated API, PostgreSQL, private artifact storage, tenant isolation, audit logging, backup/restore, and configured provider policy.
3. **Hybrid institutional deployment:** private workers and local inference near restricted research data, with cloud model use only for explicitly approved content.
4. **Scale:** add dedicated queues, durable workflow execution, GPU workers, and service extraction only in response to measured requirements.

Hybrid refers first to model inference and data governance. It does not require a complex hybrid cloud application deployment in the first milestone.

## 9. Package boundaries

Target package boundaries, implemented incrementally:

- `api/`: FastAPI routes and streaming endpoints.
- `identity/`: authenticated principal, organisations, memberships, roles.
- `projects/`: workspaces and tenant-scoped project state.
- `agents/`: planning, conversation and orchestration logic; no direct shell execution.
- `llm/`: provider adapters, capability registry, routing and policy enforcement.
- `security/`: authorization, approval policy, sandbox rules and audit.
- `workflows/`: durable research task lifecycle and checkpoint state.
- `tools/`: versioned tool contracts, allowlist registry and adapters.
- `literature/` and `knowledge/`: source connectors, document parsing and retrieval.
- `evidence/`: claims, source locators, evidence review and contradictions.
- `datasets/`, `omics/`, `structure/`, `docking/`: domain-specific scientific capabilities.
- `storage/`: database, artifact and provenance abstractions.
- `reports/`: evidence-linked report models and renderers.
- `evaluation/`: quality, safety, scientific and operational benchmarks.

## 10. Technology choices and deferrals

Keep Python, FastAPI, Pydantic, pytest and Ruff. Use React + TypeScript + Vite for the primary frontend while retaining Streamlit until feature parity. Continue the current compatible model adapter as a provider adapter; evolve it behind a gateway rather than replacing it with a vendor-specific SDK by default.

Use PostgreSQL before hosted multi-user pilots. Do not add Kubernetes, a microservice mesh, multiple agent frameworks, or a vector database by default. Choose the smallest infrastructure that passes the relevant acceptance tests.
