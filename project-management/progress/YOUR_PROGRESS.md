# Project Owner — Development Progress

**Last updated:** 2026-11-28  
**Operating model:** Single owner; all workstreams are managed in one repository and sequenced through focused branches.

## Current baseline

- Repository and CI bootstrap are present on main.
- Existing work in draft PRs #1–#5 includes a first-generation scientific tool SDK, protein composition, FASTA validation, an exploratory OSMR benchmark protocol/source screen, omics validation, and 10x MEX validation.
- PR #5 CI is green on its latest verified head. The other PRs remain unmerged and require their own review before adoption.
- The repository does not yet have a complete research application, persistent project state, literature RAG, isolated scientific workers, or an integrated docking workflow.

## Current work

- **Branch:** feat/single-owner-app-foundation
- **Objective:** retire the former two-lead assumptions and implement the first runnable browser/API research-planning slice.
- **Scope:** FastAPI, Streamlit workspace, OpenAI-compatible model adapter, strict research-plan models, API tests, setup documentation.
- **Scientific tool execution:** not enabled in this initial slice.

## Next milestones

1. Complete and verify the application foundation.
2. Adopt/rework the useful components from PRs #1–#5 into the consolidated development path.
3. Add persistent project/run state and literature retrieval with source-level citations.
4. Harden the tool SDK with isolated execution, approval persistence, quotas, and provenance.
5. Implement and validate an AutoDock Vina workflow before adding more expensive scientific engines.
