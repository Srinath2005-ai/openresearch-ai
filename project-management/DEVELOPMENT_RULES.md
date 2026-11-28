# Development Rules

## Branching and reviews
- Keep `main` releasable.
- Use focused branches: `feat/<subsystem>-<change>`, `fix/<area>-<change>`, or `docs/<topic>`.
- Use pull requests for integration; avoid direct commits to `main` once branch protections are configured.
- Review cross-subsystem contract changes with both engineering leads.

## Code quality
- Python 3.11; use `uv` for environments and dependency management.
- Add type hints to public interfaces and docstrings to non-obvious behavior.
- Use Ruff for linting/formatting and pytest for tests.
- Prefer small, testable modules and dependency injection over hidden global state.
- Do not add a dependency without a clear use case.

## Scientific integrity
- Preserve raw input data; derive new artifacts rather than modifying inputs.
- Record source, license, retrieval/access date, checksum, tool version, parameters, and environment.
- Distinguish data observations, statistical associations, mechanistic hypotheses, and causal claims.
- Do not fabricate tool runs, citations, metrics, or validation results.
- Do not treat docking scores or predicted structures as evidence of therapeutic efficacy.

## Security and execution
- Never execute arbitrary LLM-generated shell commands.
- Use allowlisted tools, strict schema validation, isolated execution, and resource limits.
- Require explicit approval for external side effects, costly compute, data transfer, and destructive operations.
- Never commit secrets, tokens, private datasets, model weights, or generated data dumps.

## Tests
- Add unit tests for each new public contract and edge case.
- Add integration tests at subsystem boundaries.
- Include failure-path tests for timeout, invalid input, permission denial, and partial failure.
- Report exactly which commands were executed and whether they passed.
