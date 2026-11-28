# Scientific Engineering Lead — Progress

**Last updated:** 2026-11-28  
**Status:** First scientific SDK slice implemented; draft PR open for joint contract review.

## Ownership
Scientific tool SDK/registry, bioinformatics and transcriptomics workflows, protein sequence/structure analysis, AlphaFold integration, docking/MD adapters, scientific validation, provenance/reproducibility, OSMR benchmark, and integration oversight.

## Completed in this branch
- Proposed v1.0 strict Pydantic contracts for tool requests/results, approvals, artifact references/provenance, and execution records.
- Canonical JSON SHA-256 helper for request and input digests.
- Generic scientific tool interface and immutable tool metadata.
- Explicit allowlist registry with duplicate and exact-version protection.
- In-process executor with input/output schema validation, request-bound approval, optional expiry, structured errors, deep request snapshot, and audit metadata.
- Output wrapper for checksummed artifact references and warnings.
- First deterministic plugin: canonical protein sequence composition and approximate unmodified peptide molecular mass.
- Unit tests for contracts, registry, executor, approval replay/expiry, artifact handling, and protein sequence composition.

## Branch / PR
- Branch: `feat/scientific-tool-sdk`
- Draft PR: https://github.com/Srinath2005-ai/openresearch-ai/pull/1
- Shared contracts remain proposed pending review by the AI Platform Engineering Lead.

## Validation
- GitHub Actions run 21: **success**.
- Python 3.11.18 / pytest 8.4.2: **25 passed**.
- Ruff lint: **passed**.
- Ruff format check: **passed**.

## Known limitations / blockers
- Executor is in-process only. No process sandbox, enforced timeout, cancellation, resource quota, or network/filesystem policy.
- No database persistence or artifact store adapter yet.
- Approval objects must come from a trusted host approval service; authentication, one-time consumption, and durable idempotency are not implemented here.
- Contract schemas need review by the AI Platform Engineering Lead before being frozen.

## Next
1. Obtain joint contract review from the AI Platform Engineering Lead.
2. Add a small end-to-end integration from an orchestrator mock request to a tool result.
3. Add scientific validation layer distinct from Pydantic schema validation.
4. Design the isolated runner before integrating Vina, GROMACS, AlphaFold inference, or arbitrary external tools.
