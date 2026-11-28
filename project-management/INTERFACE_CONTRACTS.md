# Shared Interface Contracts

**Status:** Proposed implementation v1.0; joint review required before freezing.

The AI orchestration layer and scientific execution layer communicate through versioned, validated contracts. This implementation is owned jointly; the AI Platform Engineering Lead should review it before building orchestration adapters.

## Implemented contracts

| Contract | Purpose |
|---|---|
| `ToolRequest` | Request/project/run IDs, exact tool ID/version, JSON inputs, input artifact refs, requester, idempotency key, UTC timestamp |
| `ToolResult` | Terminal status, structured JSON output, output artifact refs, warnings, machine-readable errors, schema-validation flag, timing |
| `ApprovalDecision` | Approver identity, approved/rejected state, request ID, canonical request SHA-256, optional expiry |
| `ArtifactRef` | Stable artifact URI, media type, size, checksum, access classification, creation time, provenance |
| `ArtifactProvenance` | Source/version/license/retrieval metadata or producing tool/version, parameters digest, and input artifact IDs |
| `ExecutionRecord` | Request/run/tool identity, status/timing, request and input digests, input/output artifact IDs, approval ID, error codes |

All contract models use Pydantic strict mode and reject unknown fields. The schema version is `1.0`; tool implementations are separately versioned with `MAJOR.MINOR.PATCH`.

## Approval integrity
Approvals must be issued by a trusted application-side service, never by an LLM. An approval is bound to both:
- the exact `request_id`; and
- SHA-256 of canonical JSON serialization of the full request, including tool ID/version, project/run, inputs, and input artifact references.

A changed payload, tool version, or artifact reference invalidates the approval. Optional expiry is enforced by the executor. The approval service remains responsible for authenticating the approver, persisting decisions, and applying authorization policy.

Use `openresearch.contracts.digests.canonical_json_sha256` to generate the same digest in the approval service and executor.

**Important current limitation:** The executor does not persist/consume approval decisions or enforce one-time use and idempotency. A repeated execution of the exact same request with the same still-valid approval can run again. The host approval/persistence layer must prevent duplicate side effects before side-effecting tools are enabled.

## Execution lifecycle
1. Take a deep snapshot of the validated request.
2. Hash the JSON-compatible request envelope.
3. Resolve an explicitly registered tool by exact ID and version.
4. Validate inputs against that tool's Pydantic input model.
5. Enforce required approval, including request digest match and expiry.
6. Execute the adapter.
7. Validate output against its Pydantic output model.
8. Return a structured `ToolResult` and `ExecutionRecord`, including output artifact references and warnings where provided.

A successful process return is not equivalent to scientific validation. Output schema validation and domain-specific scientific validation must remain separate.

## Current executor boundary
The initial executor is in-process and is not a sandbox. It has no enforced timeout, cancellation, resource quotas, filesystem isolation, or network policy. Only trusted, deterministic, short-running adapters may be registered. External scientific binaries and arbitrary/user-provided code are out of scope until the isolated runner is implemented.

## Contracts still to design jointly
- `ResearchRequest` and `ResearchPlan`
- Full `ApprovalRequest` and policy/risk taxonomy
- Persistent execution state, retry/idempotency semantics, and recovery
- Report manifest and source-citation model
- Storage and artifact lifecycle/access-control contracts

Do not treat this proposal as frozen until both engineering leads review it. Contract changes require compatibility tests and an explicit schema-versioning decision.
