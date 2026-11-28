# OpenResearch AI — Master Specification

**Status:** Initial baseline v0.1  
**Last updated:** 2026-11-28

## 1. Vision
Build a modular, reproducible AI research platform that assists researchers across scientific disciplines. The system should translate a research question into an auditable plan, gather and assess evidence, execute approved domain tools, validate results, and generate a report with traceable sources and artifacts.

The product is a research execution and evidence platform, not simply a conversational interface.

## 2. Product outcomes
A research run should make it possible to answer:
- What question was asked, and what scope/constraints were set?
- What plan was proposed and approved?
- Which sources, datasets, models, and tools were used?
- Which actions were performed, by which versions and parameters?
- What outputs were produced, and how were they validated?
- What failed, was skipped, or remains uncertain?
- Can another researcher reproduce the relevant steps?

## 3. Core capabilities
1. Research request intake and structured planning.
2. Literature/document retrieval with source-level citations.
3. Evidence extraction, quality assessment, contradiction handling, and synthesis.
4. A provider-neutral LLM layer supporting existing local/open-weight models and optional cloud providers.
5. Agent/workflow orchestration with checkpoints, approvals, retries, and recoverable state.
6. A versioned scientific tool SDK and allowlisted registry.
7. Domain workflows for bioinformatics, transcriptomics, sequence/structure analysis, docking, molecular dynamics, and later other disciplines.
8. Strict input/output validation and provenance capture.
9. Artifact storage and reproducible reports.
10. Evaluation, observability, access control, and audit history.

## 4. Non-goals for the first phase
- Training a general-purpose foundation model from scratch.
- Unrestricted autonomous command execution.
- Microservices or Kubernetes before an operational need is demonstrated.
- Claiming universal scientific competence from one benchmark.
- Treating model-generated content, predicted structures, expression associations, or docking scores as experimental proof.

## 5. Initial technical direction
These are starting choices, not irreversible commitments:
- Python 3.11+
- `uv` for dependency/environment management
- FastAPI for API service
- Pydantic for typed contracts and validation
- LangGraph for orchestration state where it provides clear value
- Ollama/local model adapters and optional cloud adapters
- PostgreSQL, with pgvector only where semantic retrieval needs justify it
- SQLAlchemy for persistence
- Streamlit as an initial UI, subject to validation
- pytest and Ruff
- Isolated tool execution, initially using a constrained container/sandbox
- Established scientific workflow engines (e.g. Snakemake, Nextflow, CWL) where workflow complexity and portability justify them

Do not add all proposed infrastructure in advance. Select dependencies at the point a tested capability requires them.

## 6. Autonomy and approvals
Execution is supervised. Approval must be represented in the backend state and execution record, not merely in the user interface. At minimum, approval policy must cover:
- external network/API actions;
- paid or resource-intensive compute;
- data export or transfer;
- destructive file/database changes;
- access to restricted or sensitive data.

A refusal, timeout, or missing approval must produce a clear non-execution result.

## 7. Scientific integrity
- Record provenance for inputs and outputs.
- Preserve original data and use immutable or content-addressed artifacts where practical.
- Report methods, parameters, software versions, controls, and quality checks.
- Separate technical execution success from scientific validity.
- Present contradictory evidence and uncertainty.
- Avoid causal or therapeutic claims unsupported by the evidence.
- Respect licensing and usage terms for data, software, model weights, and hosted tools.

## 8. Initial benchmark: OSMR
Investigate the evidence surrounding OSMR-related biology in schizophrenia research. The benchmark evaluates research workflow quality; it does not presume the target hypothesis is correct.

Candidate workstreams include literature synthesis, transcriptomic reanalysis, protein sequence/structure characterization, comparison of available structural predictions, and carefully justified downstream computational analyses. Each workstream requires source manifests, input validation, reproducible commands/parameters, and explicit limitations.

## 9. Success criteria
The first useful release must demonstrate one end-to-end research slice with:
- structured user request and plan;
- user approval;
- a real registered tool execution;
- validated structured result and artifacts;
- complete execution/provenance record;
- report generation with traceable sources;
- tests of success and failure paths.

Longer-term evaluation must include distinct research domains and measure citation correctness, tool correctness, reproducibility, recovery behavior, safety, and scientific calibration.

## 10. Team and governance
Two engineering leads share responsibility for contracts, architecture, security, integration, release quality, and scientific honesty. Ownership boundaries are documented in `TEAM_OWNERSHIP.md`.
