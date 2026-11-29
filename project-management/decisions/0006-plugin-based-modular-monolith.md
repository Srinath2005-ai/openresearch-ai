# ADR-0006 — Plugin-based modular monolith

- **Status:** Accepted
- **Date:** 2026-11-29
- **Context:** OpenResearch AI needs independent feature development and optional activation for voice, molecular docking, literature, transcriptomics, protein analysis, and reporting. Parallel engineering chats also need stable boundaries to avoid conflicting edits. Starting with one service per feature would impose unnecessary deployment and operations work.
- **Decision:** Adopt a plugin-based modular monolith. The FastAPI core owns identity, project authorization, model/data policy, orchestration, approvals, audit, shared persistence, plugin lifecycle, and stable contracts. Built-in plugins contribute namespaced API routers, typed tools, validated configuration, health checks, and compiled React components through approved extension slots. Initial plugin code ships in the repository and is trusted/reviewed; browser users cannot upload or execute arbitrary plugin code. Existing API routes and domain implementations are wrapped incrementally and remain backward-compatible.
- **Alternatives considered:**
  - Separate microservice for each feature: rejected initially due to operational complexity and current team/resource constraints.
  - Arbitrary runtime Python/JavaScript plugin uploads: rejected due to security and supply-chain risk.
  - Keep all feature logic directly in the core app: rejected because it creates tight coupling and blocks independent development.
- **Consequences:**
  - Feature workstreams can develop in independently owned plugin folders and Git branches after shared contracts are frozen.
  - The core remains the only authority for identity, authorization, model/data policy, approvals, and artifact ownership.
  - Plugin execution is limited to typed, registered tools; arbitrary model-generated code is not executable.
  - Frontend plugins are statically compiled and allowlisted in the initial release.
  - Third-party package signing, isolated execution, and marketplace distribution are future work after security and compatibility gates.
  - See [PLUGIN_ARCHITECTURE.md](../PLUGIN_ARCHITECTURE.md) for the implementation contract and file ownership boundaries.
