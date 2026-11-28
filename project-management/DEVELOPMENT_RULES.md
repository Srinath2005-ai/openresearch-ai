# Development Rules

## Ownership and decisions

- This is a single-owner project. The repository owner makes product, scientific, data-governance, approval, merge, and release decisions.
- AI coding assistance may implement code, tests, and documentation, but all changes are subject to review.
- Do not wait for a second engineering lead or assume cross-team sign-off is required.
- Record material architecture decisions in project-management/decisions/.

## Branching and reviews

- Keep main releasable.
- Use focused branches: feat/<area>-<change>, fix/<area>-<change>, or docs/<topic>.
- Use pull requests for meaningful integration; avoid direct commits to main.
- Keep existing draft PRs until their work is reviewed and deliberately adopted, superseded, or closed.
- Never merge solely because CI passes.

## Code quality

- Python 3.11+; use uv for environment and dependency management.
- Add type hints to public interfaces and docstrings to non-obvious behaviour.
- Use Ruff for linting/formatting and pytest for tests.
- Prefer small, testable modules and dependency injection over hidden global state.
- Avoid a dependency unless there is a clear use case.
- Keep the first deployment a modular monolith. Add infrastructure only when a tested capability requires it.

## AI and scientific execution

- Models propose plans and typed requests; they do not run arbitrary commands.
- Never execute model-generated shell, Python, SQL, or filesystem instructions directly.
- Use an explicit allowlist, strict input/output schemas, isolated execution, resource limits, and audit records.
- Require explicit approval for external side effects, costly compute, data transfer, restricted data access, and destructive operations.
- Distinguish technical execution success from scientific validity.
- Do not invent tool runs, citations, metrics, or validation results.

## Scientific integrity

- Preserve raw input data; derive new artifacts rather than modifying inputs.
- Record source, license/terms, retrieval/access date, checksum, tool version, parameters, and environment.
- Distinguish observations, statistical associations, mechanistic hypotheses, and causal claims.
- Do not treat docking scores or predicted structures as evidence of therapeutic efficacy.
- Document the assumptions and limitations of each workflow.

## Tests

- Add unit tests for each new public contract and edge case.
- Add integration tests at subsystem boundaries.
- Include failure-path tests for timeouts, invalid input, permission denial, and partial failure.
- Report exactly which commands were executed and whether they passed.
