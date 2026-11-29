# Architecture Decision Record Log

Record significant decisions with date, status, context, decision, alternatives, and consequences.

## ADR-0001 — Start with a modular monolith
- **Status:** Accepted as initial direction
- **Date:** 2026-11-28
- **Context:** Early development has two engineers and several tightly coupled domains.
- **Decision:** Begin with a modular monolith and explicit internal contracts.
- **Alternatives:** Microservices from day one.
- **Consequences:** Lower operational complexity; module boundaries must be enforced in code and tests. Revisit only when measured scaling or isolation requirements justify it.

## ADR-0002 — Do not train a foundation model initially
- **Status:** Accepted as initial direction
- **Date:** 2026-11-28
- **Context:** Foundation-model training would consume disproportionate compute and engineering effort before platform value is validated.
- **Decision:** Use existing open-weight models initially, with optional cloud adapters.
- **Consequences:** Focus engineering on orchestration, evidence quality, tool execution, and evaluation. Reassess model customization after measurable gaps are identified.

## ADR-0003 — Supervised execution
- **Status:** Accepted as initial direction
- **Date:** 2026-11-28
- **Context:** Scientific tools may be expensive, destructive, privacy-sensitive, or externally visible.
- **Decision:** Require explicit approval for consequential, external, costly, or destructive operations; all tool execution is policy-gated.
- **Consequences:** Approval is part of the core state machine, not a UI-only feature.

## ADR-0004 — OSMR is a benchmark, not a presupposed conclusion
- **Status:** Accepted
- **Date:** 2026-11-28
- **Context:** The initial use case explores OSMR-related biology in schizophrenia.
- **Decision:** Assess research capability and evidence quality without assuming OSMR is causal or therapeutically valid.
- **Consequences:** Reports must present uncertainty, counterevidence, and limits of computational evidence.

## ADR-0006 — Plugin-based modular monolith
- **Status:** Accepted
- **Date:** 2026-11-29
- **Context:** The platform needs independently developed, optional research capabilities without introducing a microservice per feature or permitting untrusted runtime code.
- **Decision:** Keep one FastAPI modular monolith; core owns identity, authorization, data policy, orchestration, approvals, audit and shared contracts. Built-in plugins register typed tools, namespaced routes and statically compiled React components through approved extension slots. Third-party code installation is deferred until package trust and isolation controls exist. See [PLUGIN_ARCHITECTURE.md](../PLUGIN_ARCHITECTURE.md).
- **Consequences:** Plugin-specific work can proceed in isolated folders and branches after the shared contract is agreed; the core remains authoritative for policy and execution.

## ADR-0005 — Nine-phase React, biomedical-first, hybrid product roadmap
- **Status:** Accepted
- **Date:** 2026-11-29
- **Context:** The prototype is moving toward a unified research product with a modern frontend, evaluated hybrid model routing, autonomous-but-supervised workflows, broad literature analysis, and biomedical-first domain coverage.
- **Decision:** Adopt the nine-phase delivery order in [INTEGRATION_PLAN.md](../INTEGRATION_PLAN.md). React + TypeScript + Vite becomes the primary frontend; Streamlit remains supported during migration. Biomedical research across diseases and study designs is the first validated domain. Model calls remain behind the hybrid, policy-aware gateway.
- **Consequences:** Delivery is sequenced by dependencies and end-to-end acceptance tests. Existing FastAPI and Streamlit scientific workflows are preserved. Security, validation, privacy and provenance remain cross-cutting from the first phase.
