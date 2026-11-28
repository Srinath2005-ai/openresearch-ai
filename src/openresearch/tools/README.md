# Scientific Tool SDK

**Implementation status:** Initial in-process SDK on `feat/scientific-tool-sdk`.

## Components
- `tools/base.py`: typed tool interface, immutable metadata, execution context, and `ToolExecutionOutput`.
- `tools/registry.py`: explicit allowlist keyed by tool ID and exact semantic version.
- `tools/executor.py`: request digesting, input validation, approval checks, execution, output validation, and audit record creation.
- `contracts/scientific.py`: versioned request/result, approval, artifact/provenance, and execution-record models.
- `plugins/sequence/composition.py`: first deterministic built-in protein sequence analysis tool.

## Tool authoring rules
- Implement `ScientificTool[InputModel, OutputModel]`.
- Use strict Pydantic models with unknown fields forbidden.
- Assign a stable lowercase dotted `tool_id` and exact `MAJOR.MINOR.PATCH` version.
- Register each allowed implementation explicitly; duplicate ID/version pairs are rejected.
- Never expose arbitrary shell, Python, SQL, or filesystem execution to a model.
- Never log raw input sequences, files, credentials, or restricted data.

## Returning structured results and files
A tool may return its Pydantic output model directly or wrap it in `ToolExecutionOutput`:
- `data`: model-validated structured output;
- `artifacts`: tuple of `ArtifactRef` values, each with a SHA-256 checksum;
- `warnings`: non-empty warning strings.

The executor validates `data` against the registered output schema and propagates artifact references and warnings into `ToolResult` and artifact IDs into `ExecutionRecord`. Artifact bytes are not embedded in the result.

## Execution guarantees in this initial slice
- Exact tool ID/version lookup.
- JSON-compatible request envelope and canonical SHA-256 hashes.
- Pydantic input and output schema validation.
- Approval matching on request ID and canonical request digest, with optional expiry.
- Structured terminal result and execution record, including input/output artifact IDs and error codes.

## Important limitations
The current executor runs tools **in the application process**. It does not provide process isolation, network policy, filesystem isolation, resource quotas, cancellation, or enforced timeouts. Do not register AutoDock Vina, GROMACS, AlphaFold inference, arbitrary scripts, or untrusted plugins in this executor. Those require a separately designed isolated runner and policy layer.

Approval decisions are assumed to come from a trusted, authenticated host service. The executor does not authenticate approvers, persist approvals, consume approvals exactly once, or enforce idempotency across retries/process restarts. The host service must implement those properties before allowing side-effecting tools.

Pydantic output validation establishes schema conformance only. Scientific/domain validation is a separate step and is not implemented by the executor.
