# OpenResearch AI — Master Specification

**Status:** Active product baseline v0.3  
**Last updated:** 2026-11-29

## 1. Vision

Build a modular, reproducible research platform for independent researchers and research teams. Its central capability is a universal research-landscape engine: discover relevant scholarly work, read legally accessible full text, extract study-aware structured evidence, compare findings, and identify what has been done, what authors explicitly say was not done, what is not reported, and what was not found in the defined review corpus.

The first complete domain pack is biomedical research across diseases, interventions, mechanisms, populations, and study designs. The core workflow and evidence model must remain domain-agnostic so additional scientific disciplines can be added through independently evaluated domain packs.

The system also translates research questions into auditable plans, executes approved domain tools, validates computational results, and generates reports with traceable sources and artifacts. OpenResearch AI is a research discovery, evidence, and execution platform with a conversational interface—not simply a chatbot with scientific prompts.

The target full-text and research-gap capability is specified in [Universal Research Engine](UNIVERSAL_RESEARCH_ENGINE.md).

## 2. Product outcomes

For every research task, the platform should answer:
- What question was asked, and what scope and constraints were set?
- What plan was proposed, revised, and approved?
- Which sources, datasets, models, and tools were used?
- Which actions were performed, with which versions and parameters?
- What outputs were produced, and how were they validated?
- What failed, was skipped, or remains uncertain?
- Can another authorised researcher reproduce the relevant steps?
- Which users and organisation had access to the project and its outputs?

## 3. Core capabilities

1. Research question intake, scope definition, and structured search-strategy generation.
2. Federated scholarly discovery with provider-neutral connectors, pagination, deduplication, and search-coverage manifests.
3. Rights-aware full-text acquisition, document parsing, and stable section/page/table/figure locators.
4. Study-design classification and structured extraction using a universal core schema plus domain-specific profiles.
5. Evidence records linked to exact source passages, with uncertainty, contradictions, and human-review history.
6. Research-landscape synthesis that distinguishes performed work, explicitly unperformed work, negative/failed attempts, unreported information, inaccessible sources, and gaps in the reviewed corpus.
7. Fast conversational assistance and persistent project context.
8. Hybrid, provider-neutral model access across approved cloud and local models.
9. Supervised orchestration with checkpoints, approvals, retries, and recoverable state.
10. A versioned scientific tool SDK and explicit allowlist registry.
11. Domain workflows, beginning with biomedical datasets, transcriptomics, sequence/structure analysis, and other validated workflows.
12. Strict input/output validation, provenance capture, personal and organisation workspaces, artifact storage, evaluation, observability, and audit history.

## 4. Accepted product decisions

The accepted decisions are recorded in [ADR 0003](decisions/0003-hybrid-supervised-multiuser-architecture.md) and [ADR 0005](decisions/0005-nine-phase-react-biomedical-hybrid-roadmap.md).

| Dimension | Decision | Implementation meaning |
|---|---|---|
| Research scope | Biomedical first | Support diseases and biomedical study designs through domain profiles; extend to other sciences only with independent evaluation |
| Frontend | React + TypeScript + Vite | Primary product UI; retain Streamlit until tested workflow parity |
| Model deployment | Hybrid | Provider-neutral gateway routes to approved, evaluated cloud or local models under project data policies |
| Autonomy | Supervised | The agent plans and works through registered tools; policy gates and human approvals control consequential actions |
| Target users | Individuals and teams | Personal workspaces plus organisation workspaces, shared projects, and backend-enforced roles |

The repository remains a single-owner software project. Product multi-tenancy does not change repository governance.

## 5. Non-goals

- Training a general-purpose foundation model from scratch.
- Unrestricted autonomous command execution.
- Microservices or Kubernetes before a demonstrated operational need.
- Claiming universal scientific competence from one benchmark.
- Treating model-generated content, predicted structures, expression associations, or docking scores as experimental proof.
- Sending private research data to cloud providers without explicit project-level permission.
- Rewriting the current backend or deleting Streamlit before the React frontend reaches tested feature parity.

## 6. Application architecture

Start with a Python modular monolith and explicit package boundaries.

- **UI:** React + TypeScript + Vite is the primary product frontend. Keep the existing Streamlit application available during migration and remove it only after workflow parity is tested.
- **API:** FastAPI for conversations, projects, requests, approvals, files, and task status.
- **Identity and tenancy:** authenticated users, personal workspaces, organisations, memberships, roles, and project-level authorization.
- **Conversation:** a low-latency path for streaming answers and follow-up questions.
- **Agent/workflows:** a separate durable work path for plans, tool requests, checkpoints, approvals, retries, and reports.
- **Models:** one Model Gateway for provider adapters, routing, capability selection, privacy enforcement, and usage records.
- **Knowledge:** source discovery, document ingestion, retrieval, citations, and evidence records.
- **Scientific execution:** typed tool registry and isolated workers with resource limits.
- **Validation/provenance:** schema validation, scientific checks, checksums, versions, parameters, logs, and reproducible artifacts.
- **Persistence:** SQLite for local single-user development where appropriate; migration-backed PostgreSQL before hosted multi-user use.
- **Files:** local artifact storage during development; private object storage when remote or multi-user deployment requires it.

Do not add Redis, Temporal, vector infrastructure, or microservices merely because they appear in a reference architecture. Add them when a working capability requires them.

## 7. Hybrid model strategy

All model calls pass through the Model Gateway. Application services must not embed provider URLs or keys.

Routing considers:
- task class (quick chat, structured planning, evidence synthesis, embedding, classification);
- required reasoning and context capability;
- project data classification and allowed providers;
- latency, availability, cost limits, and configured preference.

Support `local_only`, `hybrid_approved`, and `cloud_allowed` project policies. New projects must not send private uploaded files or restricted team material to remote models unless an authorised owner explicitly permits that data class. Provider failover must re-check policy and must never silently route private context to a disallowed provider.

Record the provider, model, task type, policy outcome, and available usage/cost metadata. Local models are not considered equivalent to hosted reasoning models without evaluation. Fine-tuning is optional and must be justified by a measured failure mode and held-out evaluation.

## 8. Supervised autonomy and execution policy

The agent proposes plans and typed tool requests. Deterministic policy, schema validation, and persisted approvals determine what runs.

- The researcher can inspect and revise the proposed plan.
- Low-risk read-only actions may run within an explicitly initiated task and configured connector policy.
- Require approval for resource-intensive or paid compute, large downloads, restricted-data access, external data transfer, consequential external side effects, and destructive changes.
- Bind approval to the precise action, tool version, parameters, input checksums, destination, estimated cost, approver, timestamp, and expiry.
- Rejected, expired, missing, or mismatched approvals produce non-execution.
- Never expose arbitrary shell, Python, SQL, or unrestricted filesystem operations to the model.
- Persist task state and progress; support interruption, cancellation, retries, and recovery.

## 9. Individual and team workspaces

Support personal workspaces and organisation workspaces. Organisations contain memberships and shared projects. Initial roles are owner, admin, researcher, and viewer.

Every API request must derive identity from a verified authentication context. The service/repository layer must scope reads and writes to workspaces the user is authorised to access. Project identifiers, hidden UI elements, or user-supplied owner IDs are not proof of permission.

The multi-user milestone includes tenant isolation tests for projects, conversations, research runs, evidence, approvals, and artifact downloads. Organisation collaboration features such as comments and shared activity views follow after authorization is established.

## 10. Scientific tool integration

Scientific software remains the source of computational results. OpenResearch AI integrates tools through versioned adapters.

Initial workflows may include:
- PubMed literature retrieval and evidence curation;
- GEO discovery and dataset eligibility checks;
- transcriptomic analysis with defensible raw-count input and sample metadata;
- pathway analysis with explicit external-transfer approval;
- protein sequence/structure retrieval and assessment;
- docking only when the biological question, ligand, receptor, and binding site justify it.

Predicted structures and docking scores are hypothesis-generating computational outputs, not experimental binding validation or therapeutic evidence. Dataset suitability must be determined from provenance and experimental design, not file appearance alone.

## 11. Scientific integrity and data governance

- Preserve original data; create derived artifacts rather than modifying inputs.
- Record source, license/terms, retrieval/access date, checksum, tool/model version, parameters, and environment.
- Separate technical execution success from scientific validity.
- Present contradictory evidence, uncertainty, and alternative explanations.
- Distinguish observations, associations, mechanistic hypotheses, and causal claims.
- Respect licensing and usage terms for datasets, software, model weights, and hosted services.
- Treat documents, websites, model output, dataset metadata, and tool output as untrusted input; embedded instructions never override system policy.

## 12. Evaluation benchmark: OSMR and diverse research questions

The OSMR schizophrenia investigation is one benchmark case, not the product's defining use case. It must not presume that OSMR is causal, pathogenic, or therapeutically validated.

Use OSMR as an end-to-end test of search coverage, access-state handling, paper parsing, exact passage citation, study-aware extraction, statistical fidelity, contradiction handling, and "done / not done" semantics. Add separate benchmark questions across multiple diseases and biomedical study designs, including clinical, observational, preclinical, wet-lab, omics, computational, and review studies.

Each benchmark requires a manually annotated reference set, explicit search scope, source manifest, validated inputs, and independent human adjudication. Do not claim generality or universal research competence from one disease or one study design.

## 13. Success criteria

The first useful multi-user release must demonstrate:
- an authenticated user working in a personal or organisation workspace;
- a structured research request and editable plan;
- a model route that obeys project privacy policy;
- at least one real registered tool execution;
- matching human approval for consequential actions;
- validated results and artifacts;
- complete execution and provenance records;
- report generation with traceable sources;
- cross-tenant access-denial tests and workflow failure-path tests.

Longer-term evaluation measures citation correctness, source coverage, contradiction handling, tool correctness, reproducibility, recovery, privacy enforcement, latency, cost, and scientific calibration.

## 14. Ownership and governance

This remains a single-owner project. The repository owner controls product direction, scientific acceptance, data governance, approvals, merges, and releases. AI development assistance may implement and review changes but does not replace human decision-making.
