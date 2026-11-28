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
- First deterministic plugin: canonical protein sequence composition and approximate unmodified peptide molecular mass.
- Unit tests for contracts, registry, executor, approval replay/expiry, and protein sequence composition.

## Branch / PR
- Branch: `feat/scientific-tool-sdk`
- PR: not opened yet; waiting for review of the proposed shared contracts.

## Tests and validation
- An initial local test pass on the first SDK snapshot reported 17 passed.
- Additional tests were added after tightening approval binding and artifact provenance; the current branch test suite still needs a fresh run.
- GitHub Actions status has not yet been verified.

## Known limitations / blockers
- Executor is in-process only. No process sandbox, enforced timeout, cancellation, resource quota, or network/filesystem policy.
- No database persistence or artifact store adapter yet.
- Approval objects must come from a trusted host approval service; authentication and persistence are not implemented here.
- Contract schemas need review by the AI Platform Engineering Lead before being frozen.

## Next
1. Run current branch tests and Ruff, then fix all failures.
2. Obtain joint contract review from the AI Platform Engineering Lead.
3. Add a small end-to-end integration from orchestrator mock request to tool result.
4. Design the isolated runner before integrating Vina, GROMACS, AlphaFold inference, or arbitrary external tools.
