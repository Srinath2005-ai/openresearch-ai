# Shared Interface Contracts

**Status:** Draft requirements; exact schemas are not yet frozen.

The AI orchestration layer and scientific execution layer must communicate through versioned, validated contracts. Do not maintain divergent copies of the same request/result models.

## Required contract families
- `ResearchRequest`: project/run context, research question, scope, constraints, user intent.
- `ResearchPlan`: ordered steps, dependencies, proposed tools/sources, resource estimates, risk classification, approval requirements.
- `ToolRequest`: tool ID/version, validated structured inputs, artifact references, run/correlation IDs, requested resource profile.
- `ToolResult`: status, structured output, artifact references, warnings, machine-readable errors, validation summary.
- `ApprovalRequest`: action summary, reason, risk, resource/data impact, expiration, decision identity/time.
- `ExecutionRecord`: request/result linkage, tool version, parameters, timestamps, environment, logs, approval evidence, retry/idempotency information.
- `ArtifactRef`: stable artifact ID/URI, media type, size, checksum, provenance, access classification.
- `ReportManifest`: report sections, source references, method/run/artifact links, limitations.

## Cross-cutting requirements
Every relevant contract should include:
- explicit schema version;
- stable project, run, and correlation identifiers;
- structured status/error information;
- timestamps with timezone;
- typed references rather than embedding large files;
- provenance and integrity metadata where applicable;
- backward-compatibility policy.

## Design requirements
- Use strict Pydantic models; reject unknown fields at external trust boundaries unless extension fields are explicitly designed.
- Do not use arbitrary dictionaries as a substitute for typed domain models.
- Separate user-facing prose from machine-readable status and error codes.
- Model approval and refusal as explicit lifecycle states.
- Tool output schema validation must be separate from domain-specific scientific validation.
- Define idempotency and retry semantics before supporting retries for operations with side effects.

## Next step
The two leads must jointly review and freeze the initial schemas before substantial agent/tool integration. Add contract tests and a schema-versioning policy in the same change.
