# System Architecture

**Status:** Initial target architecture v0.1

## 1. Architectural style
Start with a **modular monolith**: one deployable application with explicit package boundaries and shared, versioned contracts. Do not create a network service for every module. Extract a service only when a measured need for independent scaling, isolation, deployment, or ownership justifies the added operational cost.

## 2. Logical components

```text
Research UI / API
       |
Research request + project state
       |
AI orchestration (plans, agents, checkpoints, approvals)
       |
Versioned shared contracts
       |
Policy / permission gate
       |
Scientific tool registry
       |
Isolated tool adapters and workflow runners
       |
Validation + provenance + artifact storage
       |
Evidence synthesis and report generation
```

### AI platform subsystem
- API routes and request lifecycle
- LLM provider interface, model routing, structured output
- Research planning and orchestration graphs
- Literature retrieval, document ingestion, and knowledge retrieval
- Project/conversation state and UI
- AI-specific evaluation

### Scientific engineering subsystem
- Scientific tool SDK, metadata, registry, adapters
- Bioinformatics and transcriptomics workflows
- Sequence and structure analysis
- AlphaFold result ingestion/integration
- Docking and molecular-dynamics adapters
- Scientific validation, provenance, reproducibility
- OSMR benchmark workflow definitions

### Shared platform components
- Versioned Pydantic contracts
- Authentication, permissions, approval policy, and audit events
- Artifact references and storage abstraction
- Report schema and rendering interface
- Configuration, observability, and integration tests

## 3. Execution lifecycle
The precise state machine will be defined in the shared contracts. The intended lifecycle is:

1. Receive and validate research request.
2. Generate structured plan and identify tools, sources, risks, and resource needs.
3. Request approval where policy requires it.
4. Validate each tool request against the registered schema and permissions.
5. Execute in a constrained environment with time/resource limits.
6. Capture logs, status, output artifact references, checksums, versions, and parameters.
7. Validate outputs independently of process exit status.
8. Persist run record and provenance.
9. Synthesize evidence and produce a report with citations and limitations.

Retries must be idempotent where possible and must not duplicate external side effects.

## 4. Package boundaries
- `api/`: HTTP boundary; no scientific logic.
- `llm/`: provider adapters and model routing.
- `agents/`: reasoning/orchestration logic; no direct shell execution.
- `workflows/orchestration/`: AI control flow.
- `tools/` and `plugins/`: scientific tool contracts, registry, and adapters.
- `workflows/scientific/`: reproducible scientific pipelines.
- `validation/`: scientific input/output checks.
- `knowledge/`: literature and retrieval components.
- `reports/`: report models and renderers.
- `storage/`: artifact and metadata persistence abstractions.
- `security/`: permissions, approval, isolation, and audit policy.

## 5. Trust boundaries and security
Documents, web pages, model output, datasets, and tool output are untrusted. Retrieved instructions must never override system policy. Models propose plans and tool requests; deterministic policy and schema validation decide whether execution is allowed. Do not expose arbitrary shell, Python, SQL, or filesystem access to the model.

## 6. Workflow portability
Use direct adapters for simple tools. For multi-step, portable scientific pipelines, evaluate Snakemake, Nextflow, or CWL rather than building a bespoke workflow language. Choose one based on concrete pipeline requirements and team familiarity.

## 7. Deployment evolution
Initial development can run locally with optional remote model/scientific compute. Add PostgreSQL, vector search, workers, Redis, object storage, or distributed execution only when a working vertical slice requires them. Local laptop constraints must not be confused with the platform's eventual deployment requirements.
