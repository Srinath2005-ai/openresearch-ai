# OpenResearch AI — Master Specification

**Status:** Active product baseline v0.2  
**Last updated:** 2026-11-28

## 1. Vision

Build a modular, reproducible AI research platform that assists researchers across scientific disciplines. The system translates research questions into auditable plans, gathers and assesses evidence, executes approved domain tools, validates results, and generates reports with traceable sources and artifacts.

The product is a research execution and evidence platform, not simply a conversational interface.

## 2. Product outcomes

For every research run, the platform should answer:
- What question was asked, and what scope/constraints were set?
- What plan was proposed, revised, and approved?
- Which sources, datasets, models, and tools were used?
- Which actions were performed, with which versions and parameters?
- What outputs were produced, and how were they validated?
- What failed, was skipped, or remains uncertain?
- Can another researcher reproduce the relevant steps?

## 3. Core capabilities

1. Research request intake and structured planning.
2. Literature/document retrieval with source-level citations.
3. Evidence extraction, quality assessment, contradiction handling, and synthesis.
4. Provider-neutral LLM integration for existing local/open-weight models and optional cloud providers.
5. Orchestration with checkpoints, approvals, retries, and recoverable state.
6. A versioned scientific tool SDK and explicit allowlist registry.
7. Domain workflows for bioinformatics, transcriptomics, sequence/structure analysis, docking, molecular dynamics, and later other disciplines.
8. Strict input/output validation and provenance capture.
9. Artifact storage and reproducible reports.
10. Evaluation, observability, access control, and audit history.

## 4. Non-goals for the first phase

- Training a general-purpose foundation model from scratch.
- Unrestricted autonomous command execution.
- Microservices or Kubernetes before a demonstrated operational need.
- Claiming universal scientific competence from one benchmark.
- Treating model-generated content, predicted structures, expression associations, or docking scores as experimental proof.
- Building a complex frontend before the first scientific vertical slice works.

## 5. Product architecture

The initial product is a browser-based application backed by a Python modular monolith.

- **UI:** Streamlit for the initial research workspace; a richer frontend may replace it after usage requirements are understood.
- **API:** FastAPI for research requests, project state, file references, approvals, and results.
- **AI:** provider-neutral model adapter; structured planning and evidence synthesis; LangGraph only where persistence/checkpoint semantics justify it.
- **Knowledge:** document ingestion, literature metadata, search/retrieval, source-level citations, and evidence records.
- **Scientific execution:** explicit tool registry and adapters, isolated workers, resource controls, and workflow definitions.
- **Validation/provenance:** schema validation, domain checks, checksums, versions, parameters, logs, and reproducible artifacts.
- **Persistence:** SQLite for local prototype where appropriate; PostgreSQL for multi-user/hosted operation when needed.
- **Compute:** laptop for development; remote CPU/GPU workers for workloads that exceed local capacity.

The AI proposes plans and structured tool requests. Deterministic policy, validated schemas, and human approvals control what actually runs.

## 6. AI and model strategy

Do not train a foundation model from scratch. The initial strategy is:
1. connect an existing hosted or locally served instruction model through a provider-neutral API;
2. implement structured-output planning and tool selection using registered tool metadata;
3. add retrieval-augmented generation over permitted scientific documents and datasets;
4. build reviewed examples and evaluation sets from real task outcomes;
5. consider supervised fine-tuning or LoRA only after a measurable failure mode and sufficient high-quality training examples exist.

RAG provides access to specific and changing research knowledge. Fine-tuning may improve repeatable behaviours and output formats; it does not replace evidence retrieval or scientific software.

Models must not invent citations, scientific metrics, tool outputs, or execution records. Every tool result must originate from an actual registered execution.

## 7. Scientific tool integration

Scientific software remains the source of computational results. OpenResearch AI integrates tools through versioned adapters instead of recreating them.

Initial target workflow:
- structure and ligand input validation;
- documented receptor/ligand preparation and binding-site provenance;
- AutoDock Vina execution in an isolated worker;
- optional GNINA rescoring where compute and methodology justify it;
- pose, interaction, geometry, and control analysis;
- validated result interpretation and report generation.

Later extensions may include GROMACS and additional bioinformatics/structure tools. Small-molecule docking must only be selected when the biological question, ligand, receptor structure, and binding site justify it. A docking score is not experimental binding affinity or evidence of therapeutic efficacy.

## 8. Autonomy and approvals

Execution is supervised. Approval is represented in backend state and the execution record, not merely in the UI. At minimum, approval policy covers:
- external network/API actions;
- paid or resource-intensive compute;
- data export or transfer;
- destructive file/database changes;
- access to restricted or sensitive data.

Missing, expired, or rejected approval must result in non-execution.

## 9. Scientific integrity and data governance

- Preserve original data; derive new artifacts rather than modifying inputs.
- Record provenance for inputs and outputs.
- Record source, license/terms, retrieval/access date, checksum, tool/model version, parameters, and environment.
- Separate technical execution success from scientific validity.
- Present contradictory evidence and uncertainty.
- Avoid causal or therapeutic claims unsupported by the evidence.
- Respect licensing and usage terms for datasets, software, model weights, and hosted tools.

## 10. Initial benchmark: OSMR

Investigate evidence surrounding OSMR-related biology in schizophrenia research. The benchmark evaluates research workflow quality; it does not presume the target hypothesis is correct.

Candidate workstreams include literature synthesis, transcriptomic reanalysis, protein sequence/structure characterization, comparison of structural predictions, and carefully justified downstream computational analyses. Each workstream requires source manifests, input validation, reproducible commands/parameters, and explicit limitations.

## 11. Success criteria

The first useful release must demonstrate an end-to-end research slice with:
- structured user request and plan;
- user approval;
- an actual registered tool execution;
- validated structured result and artifacts;
- complete execution/provenance record;
- report generation with traceable sources;
- tests covering success and failure paths.

Longer-term evaluation must include distinct research domains and measure citation correctness, tool correctness, reproducibility, recovery behaviour, safety, and scientific calibration.

## 12. Ownership and governance

This is a single-owner project. The repository owner controls product direction, scientific acceptance, data governance, approvals, merges, and releases. AI development assistance can implement and review proposed changes but does not replace human decision-making. See TEAM_OWNERSHIP.md.
