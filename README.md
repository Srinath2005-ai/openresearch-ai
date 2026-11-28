# OpenResearch AI

**An open-source, modular platform for reproducible AI-assisted scientific research.**

OpenResearch AI aims to help researchers formulate questions, plan investigations, retrieve and evaluate evidence, execute approved scientific tools, validate outputs, preserve provenance, and produce reproducible research reports.

> **Project status:** Early development. Architecture and interfaces are being established; the platform is not yet ready for scientific or production use.

## Design principles
- **Evidence before conclusions:** distinguish observations, associations, hypotheses, and causal claims.
- **Reproducibility by default:** record data sources, checksums, software versions, parameters, and execution history.
- **Supervised autonomy:** consequential, external, expensive, privacy-sensitive, or destructive operations require explicit approval.
- **Composable tools:** use versioned contracts and an allowlisted plugin registry rather than arbitrary model-generated command execution.
- **Model flexibility:** support existing local/open-weight and optional cloud models through provider-neutral interfaces.
- **Modular engineering:** begin as a modular monolith; introduce distributed services only when measured needs justify them.
- **Scientific humility:** report uncertainty, counterevidence, and limitations.

## Initial benchmark
The first benchmark investigates evidence related to OSMR biology in schizophrenia research. It is a test of platform capability, not an assumption that OSMR is causal, pathogenic, or a validated therapeutic target.

## Current scope
- AI research planning and orchestration
- Literature retrieval and evidence synthesis
- Scientific tool registry and execution lifecycle
- Bioinformatics, transcriptomics, and protein structure workflows
- Input/output validation and provenance
- Reproducible report generation
- Evaluation, permissions, and auditability

## Repository guide
- `project-management/` — team ownership, decisions, plans, and progress
- `contracts/` — versioned interfaces shared by subsystems
- `src/openresearch/` — application packages
- `benchmarks/` — benchmark definitions and evaluation
- `tests/` — unit, integration, workflow, security, and benchmark tests
- `docs/` — architecture and operational documentation

See [the master specification](project-management/MASTER_SPECIFICATION.md), [architecture](project-management/ARCHITECTURE.md), [team ownership](project-management/TEAM_OWNERSHIP.md), and [development rules](project-management/DEVELOPMENT_RULES.md).

## Development
The project targets Python 3.11+ and uses `uv` for environment and dependency management. Setup instructions will be expanded as the first executable vertical slice is merged.

## Scientific and data safety
Do not commit secrets, access tokens, human-subject data, restricted datasets, model weights, or large generated artifacts. Check licenses and terms for every dataset, model, and scientific tool. A successful process exit does not establish scientific validity.

## Contributing
Read [CONTRIBUTING.md](CONTRIBUTING.md) and the ownership boundaries before making changes. Cross-subsystem contract changes require review from both engineering leads.

## License
No license has been selected yet. Until a license is added, do not assume the repository grants permission to reuse or redistribute its contents.
