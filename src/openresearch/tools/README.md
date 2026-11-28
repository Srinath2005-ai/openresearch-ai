# Scientific Tool SDK

**Implementation status:** Initial in-process SDK on `feat/scientific-tool-sdk`.

## Components
- `tools/base.py`: typed tool interface, immutable metadata, execution context.
- `tools/registry.py`: explicit allowlist keyed by tool ID and exact semantic version.
- `tools/executor.py`: request digesting, input validation, approval checks, execution, output validation, and audit record creation.
- `contracts/scientific.py`: versioned request/result, approval, artifact, provenance, and execution-record models.
- `plugins/sequence/composition.py`: first deterministic built-in protein sequence analysis tool.

## Tool authoring rules
- Implement `ScientificTool[InputModel, OutputModel]`.
- Use strict Pydantic models with unknown fields forbidden.
- Assign a stable lowercase dotted `tool_id` and exact `MAJOR.MINOR.PATCH` version.
- Register each allowed implementation explicitly; duplicate ID/version pairs are rejected.
- Never expose arbitrary shell, Python, SQL, or filesystem execution to a model.
- Never log raw input sequences, files, credentials, or restricted data.

## Execution guarantees in this initial slice
- Exact tool ID/version lookup.
- JSON-compatible request envelope and canonical SHA-256 hashes.
- Pydantic input and output schema validation.
- Approval matching on request ID and canonical request digest, with optional expiry.
- Structured terminal result and execution record, including input artifact IDs and error codes.

## Important limitations
The current executor runs tools **in the application process**. It is suitable only for trusted, deterministic, short-running code. It does not provide process isolation, network policy, filesystem isolation, resource quotas, cancellation, or enforced timeouts. Do not register AutoDock Vina, GROMACS, AlphaFold, arbitrary scripts, or untrusted plugins in this executor. Those require a separately designed isolated runner and policy layer.

Pydantic output validation establishes schema conformance only. Scientific/domain validation is a separate step and is not implemented by the executor.
