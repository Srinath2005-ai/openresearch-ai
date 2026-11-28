# Contributing

OpenResearch AI is in an early architecture and implementation phase.

## Before changing code
1. Read `project-management/MASTER_SPECIFICATION.md`.
2. Check `project-management/TEAM_OWNERSHIP.md` for subsystem ownership.
3. Read `project-management/DEVELOPMENT_RULES.md`.
4. Check open decisions and progress logs to avoid duplicating work.

## Workflow
- Create a focused branch from `main`.
- Keep pull requests narrow and explain motivation, design, risks, and validation.
- Add or update tests and relevant documentation.
- Never state that a test or scientific run passed unless it was actually executed.
- Do not commit credentials, restricted data, large generated outputs, or licensed materials without review.

## Shared interfaces
Changes to request/result schemas, execution lifecycle, artifact references, approval semantics, or error taxonomies require review by both engineering leads. Update contract documentation and compatibility tests in the same pull request.

## Scientific changes
Document data provenance, software/tool versions, parameters, assumptions, controls, validation methods, and known limitations. Clearly distinguish computational predictions from experimental evidence.
