# ADR 0002 — Single-owner delivery and first application slice

**Status:** Accepted  
**Date:** 2026-11-28

## Context

The previous two-lead development arrangement has been cancelled. The repository still contains separate draft workstreams and documentation that assigns AI-platform and scientific-engineering responsibilities to different people. Continuing to design around those roles would create false dependencies and conflicting progress records.

The repository also has architecture skeletons but no complete user-facing application or functioning AI research-planning path.

## Decision

1. OpenResearch AI is managed as a single-owner project. The repository owner controls product direction, scientific acceptance, data governance, approvals, merges, and releases.
2. AI coding assistance may implement and review changes, but is not an independent project owner or scientific authority.
3. Keep the existing draft PRs #1–#5 unmerged until their code is reviewed and deliberately adopted, superseded, or closed.
4. Start with a Python modular monolith: FastAPI API, Streamlit local browser UI, provider-neutral OpenAI-compatible model adapter, and strict Pydantic contracts.
5. The first AI capability is structured research planning. It does not execute scientific tools.
6. Connect existing models for inference. Do not train a foundation model from scratch. Add RAG and task-specific fine-tuning only after implementation and evaluation justify them.
7. Scientific software remains the source of computational results. Docking, molecular dynamics, and other tools must be wrapped by validated adapters and isolated workers before they are enabled.

## Consequences

- No feature depends on a second engineering lead or cross-team co-signature.
- Work is sequenced as end-to-end vertical slices and reviewed by the owner.
- Existing validation and tool SDK work can be reused, but must be hardened and integrated.
- The first application can run locally once dependencies and an OpenAI-compatible model endpoint are configured.
- The application is not production-ready until authentication, persistence, approval enforcement, isolated scientific execution, and operational controls are implemented.

## Supersedes

The two-lead ownership allocation in TEAM_OWNERSHIP.md and the former two-lead phases in INTEGRATION_PLAN.md.
