# Scientific Engineering Lead — Progress

**Last updated:** 2026-11-28  
**Status:** First scientific SDK slice implemented on `feat/scientific-tool-sdk`; review and integration pending.

## Ownership
Scientific tool SDK/registry, bioinformatics and transcriptomics workflows, protein sequence/structure analysis, AlphaFold integration, docking/MD adapters, scientific validation, provenance/reproducibility, OSMR benchmark, and integration oversight.

## Completed in this branch
- Proposed v1.0 strict Pydantic contracts for tool requests/results, approvals, artifact references/provenance, and execution records.
- Canonical JSON SHA-256 helper for request and input digests.
- Generic scientific tool interface and immutable tool metadata.
- Explicit allowlist registry with duplicate and exact-version protection.
- In-process executor with input/output schema validation, request-bound approval, optional expiry, structured errors, and audit metadata.
- Output wrapper for checksummed artifact references and warnings.
- First deterministic plugin: canonical protein sequence composition and approximate unmodified peptide molecular mass.
- Unit tests for contracts, registry, executor, approval replay/expiry, artifact handling, and protein sequence composition.

## Branch / PR
- Branch: `feat/scientific-tool-sdk`
- Draft PR: https://github.com/Srinath2005-ai/openresearch-ai/pull/1
- Shared contracts remain proposed pending review by the AI Platform Engineering Lead.

## Tests and validation
- Isolated local test suite: 24 passed after the structured output/artifact tests were added.
- GitHub CI has run; an earlier run failed only on Ruff formatting/UTC modernization. Follow-up changes are pending a fresh successful CI run.
- Ruff lint previously passed after UTC modernization. Ruff format check still needs a successful rerun.

## Known limitations / blockers
- Executor is in-process only. No process sandbox, enforced timeout, cancellation, resource quota, or network/filesystem policy.
- No database persistence or artifact store adapter yet.
- Approval objects must come from a trusted host approval service; authentication, one-time consumption, and durable idempotency are not implemented here.
- Contract schemas need review by the AI Platform Engineering Lead before being frozen.

## Next
1. Get clean GitHub CI (Ruff lint, format, and tests).
2. Obtain joint contract review from the AI Platform Engineering Lead.
3. Add a small end-to-end integration from orchestrator mock request to tool result.
4. Design the isolated runner before integrating Vina, GROMACS, AlphaFold inference, or arbitrary external tools.
