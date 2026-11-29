# ADR 0003 — Hybrid inference, supervised autonomy, and individual/team workspaces

**Status:** Accepted  
**Date:** 2026-11-29  
**Decision owner:** Repository owner

## Context

OpenResearch AI needs to serve independent researchers as well as research groups and laboratories. It must offer responsive conversational assistance while also carrying out multi-step research tasks. The available local development hardware cannot be treated as a dependable host for high-capability scientific reasoning, and research data may be sensitive or restricted.

The existing application branch is a single-user local prototype. It contains useful research workflows and persistence, but it has no production authentication or tenant isolation, and its conversational agent does not launch scientific tools autonomously.

## Decisions

### 1. Model deployment: hybrid

Use a provider-neutral Model Gateway that can route work to approved cloud models or configured local models.

- Use capable hosted models for demanding reasoning, planning, synthesis, and other tasks when the project's data policy permits it.
- Use local models for local-only projects, offline use, and lightweight tasks where measured quality is sufficient.
- Route by task capability, latency, cost, context size, and project data policy—not by a hard-coded provider name.
- A provider fallback must never bypass privacy policy. If no permitted provider is available, pause and explain the limitation.
- Record provider, model, task type, policy decision, and usage metadata for each model call.
- Do not train a foundation model from scratch. Evaluate fine-tuning only after a measured task-specific weakness and a reviewed evaluation set exist.

Each project must have an explicit model/data policy. Support at least:
- `local_only`: project content must not be sent to remote model providers;
- `hybrid_approved`: selected content classes may be sent to named, approved remote providers;
- `cloud_allowed`: remote inference is permitted under the organisation's configured provider and retention rules.

For new projects, private uploaded files and restricted team material are not eligible for cloud transfer unless an authorised project owner explicitly enables that data class. A remote fallback is not implied by selecting hybrid as the platform strategy.

### 2. Autonomy: supervised

Use one orchestrator with specialised services and an allowlisted, typed tool registry. Models may propose plans and tool requests; deterministic backend policy decides whether a request is valid and permitted.

- The plan is visible and revisable by the researcher.
- Low-risk, read-only actions may execute within the user's explicit task scope and the project's configured connector policy.
- Require explicit approval for costly or resource-intensive compute, large downloads, restricted-data access, export or transfer of project data, external side effects, and destructive actions.
- Approval records must bind to the exact tool/version, action, parameter manifest, input artifact checksums, destination, cost estimate where available, approver, timestamp, and expiry.
- Rejected, expired, missing, or mismatched approval means no execution.
- The model receives no unrestricted shell, Python, SQL, or filesystem access.
- The user can inspect progress, pause/cancel work, change the plan, and see failures and unresolved steps.

### 3. Target users: individuals and teams

Support both:
- **Personal workspaces** for independent researchers.
- **Organisation workspaces** for laboratories, research groups, and institutions, with multiple users and shared projects.

Initial organisation roles:
- `owner`: organisation settings, membership, and all organisation projects;
- `admin`: manage members and shared resources;
- `researcher`: create and execute research work in permitted projects;
- `viewer`: read permitted projects, evidence, and reports.

Every project-owned record, API operation, conversation, run, evidence item, and artifact must be scoped to an authorised workspace/tenant. The backend enforces access; hiding UI controls is not an authorization mechanism.

The repository remains a single-owner software project. Supporting multiple product users does not reinstate the former two-lead engineering governance model.

## Architectural consequences

1. Retain a Python modular monolith with FastAPI and explicit package boundaries.
2. Keep Streamlit as the initial interface; do not rebuild the frontend before backend contracts and workflows stabilise.
3. Retain SQLite for local single-user development where appropriate. Add a migration-backed persistence layer and PostgreSQL before a hosted multi-user pilot. Do not treat the existing SQLite store as tenant-safe.
4. Add identity, organisation membership, project-level authorization, and audit records before enabling external multi-user access.
5. Centralise all model access behind the Model Gateway and all tool execution behind the policy/approval layer.
6. Preserve the existing scientific adapters, but harden them with tenant scoping, immutable input references, exact approval binding, isolated execution, and reproducibility metadata.
7. Introduce workers, object storage, a durable workflow engine, or microservices only when required by a tested capability and operational measurements.

## Risks and mitigations

- **Cloud privacy leakage:** enforce project-level data policy before constructing or sending provider requests; test that forbidden content never reaches remote adapters.
- **Weak local model quality:** maintain task capability thresholds and do not silently use a small local model for high-stakes scientific reasoning.
- **Tenant data leakage:** enforce authorization in service/repository boundaries and add cross-tenant negative tests for every resource family.
- **Approval bypass:** bind approval to exact inputs and parameters and re-check it immediately before execution.
- **Premature infrastructure:** keep the first deployment a modular monolith and defer distributed components until justified.

## Rejected alternatives

- **Local-only:** insufficient capability and hardware reliability for the intended reasoning experience, though local-only remains a supported project policy.
- **Cloud-only:** unsuitable for all privacy, offline, and institutional constraints.
- **Unsupervised execution:** unacceptable for external transfers, expensive compute, destructive actions, and research operations requiring human judgment.
- **Individual-only product:** excludes laboratory collaboration and shared research workflows.
- **Agent swarm as the starting design:** adds coordination complexity without proving better research quality; begin with one orchestrator and well-defined services.

## Acceptance criteria

This decision is implemented only when tests demonstrate:
- project policy controls which model providers may receive content;
- no provider fallback can bypass the policy;
- personal and organisation workspaces are isolated;
- role permissions are enforced by the API/service layer;
- consequential tool actions cannot run without a matching, unexpired approval;
- completed work records provider, tool, inputs, parameters, outputs, and provenance.
