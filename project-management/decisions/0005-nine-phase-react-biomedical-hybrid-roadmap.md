# ADR 0005 — Nine-Phase React, Biomedical-First, Hybrid Product Roadmap

**Status:** Accepted  
**Date:** 2026-11-29  
**Owners:** Repository owner  
**Supersedes:** No existing architecture decisions; refines the delivery sequence in ADR 0003.

## Context

The repository has a working FastAPI/Streamlit research workflow prototype, an early provider-neutral hybrid Model Gateway, a persistent research/evidence ledger, PubMed discovery, selected biomedical dataset and analysis adapters, approval-gated execution and artifact reporting.

The product must now evolve from an accumulating feature prototype into a coherent research platform. The repository owner has explicitly selected:
- biomedical research as the first validated product scope, covering multiple diseases, topics and study designs;
- React as the primary frontend;
- hybrid model infrastructure, using capable cloud models only where project data policies allow and evaluated local models where appropriate.

The existing Streamlit UI and backend workflows are valuable functioning components and must not be discarded during migration.

## Decision

Adopt the nine-phase product roadmap in this order:

1. Professional unified React experience.
2. Strong model integration and intelligent hybrid provider routing.
3. Autonomous research orchestrator and versioned tool registry.
4. Broad web and biomedical scholarly literature search.
5. Full-text paper ingestion, reading and evidence extraction.
6. Long-term research memory and task management.
7. Autonomous data and scientific workflow execution.
8. Independent scientific validation and reproducibility.
9. Multi-user platform, deployment and security rollout.

The phase plan and acceptance criteria are maintained in [INTEGRATION_PLAN.md](../INTEGRATION_PLAN.md). The universal research capability target is documented in [UNIVERSAL_RESEARCH_ENGINE.md](../UNIVERSAL_RESEARCH_ENGINE.md).

## Implementation constraints

- Keep a Python modular monolith and FastAPI as the service/API boundary.
- Add a React + TypeScript + Vite application under `frontend/`.
- Use a typed frontend API client for JSON and SSE. Vite proxies API and health routes to the local FastAPI service during development; do not add permissive global CORS policy just to support local UI development.
- Retain Streamlit until React provides tested parity for the workflows that users rely on. Existing API contracts and data stores remain the source of truth.
- Keep conversations separate from long-running research tasks. Conversation never directly runs scientific tools.
- Keep all model requests behind the provider-neutral Model Gateway. Cloud access, local inference, and fallback routing remain governed by project data policy.
- Do not use the current Qwen3 0.6B model for complex scientific reasoning or paper extraction without task-specific held-out evidence of capability.
- Biomedical is the first validated domain pack. Do not hard-code OSMR or schizophrenia assumptions into shared contracts.
- Security, privacy, evaluation, accessibility and provenance are required from Phase 1. Hosted multi-user deployment is deferred, but no new design may assume that UI hiding or possession of a resource ID is authorization.
- Preserve current scientific adapters, approval gates, evidence records, audit events and artifact provenance while integrating them into the new orchestrator.

## Consequences

### Positive
- The primary user experience becomes a modern, independently deployable React application.
- Existing backend behavior remains reusable and the Streamlit application provides a fallback during migration.
- Product work follows a dependency-aware sequence with observable end-to-end acceptance criteria.
- The first domain can be made broadly useful across biomedical diseases and study designs without falsely claiming universal cross-discipline competence.

### Costs and risks
- The repository will temporarily support two frontends.
- The React client must remain aligned with FastAPI contracts and preserve streaming/cancellation behavior.
- Hybrid inference quality, latency and cost require an explicit evaluation matrix; a provider being reachable does not demonstrate research competence.
- Literature coverage and full-text access cannot be complete for every publication. The product must show search scope, access rights and coverage limits.
- Authentication and tenant enforcement remain prerequisites before public or hosted multi-user exposure, even though that rollout is Phase 9.

## Rejected alternatives

- Rewriting the entire application before preserving current working workflows.
- Continuing to add isolated UI features without a unified application architecture.
- Treating the small local model as an adequate general scientific reasoning engine.
- Attempting every scientific discipline in the first validated release.
- Enabling unrestricted autonomous shell/Python/SQL execution.
- Removing Streamlit before React feature parity.

## Acceptance

The roadmap is adopted when:
- React has a working typed connection to existing case and streamed conversation APIs;
- Streamlit still runs as a supported legacy UI;
- model selection remains behind policy-aware gateway contracts;
- phase exit criteria are tested, not inferred from code presence.
