# Team Ownership and Collaboration

**Status:** Initial allocation v0.1

## Engineering Lead A — AI Platform Engineering
Owns:
- FastAPI backend and API layer
- LLM abstraction, local/cloud providers, and routing
- LangGraph orchestration, research planning, state, checkpoints, approvals, and recovery
- Literature retrieval, document/PDF ingestion, embeddings, and knowledge subsystem
- Research project and conversation management
- Initial Streamlit interface
- AI subsystem evaluation and tests

## Engineering Lead B — Scientific Engineering and Integration
Owns:
- Scientific tool SDK, registry, plugin interface
- Bioinformatics, genomics, and transcriptomics workflows
- Protein sequence and structure analysis
- AlphaFold integration and existing prediction ingestion
- Molecular docking adapters (e.g. AutoDock Vina) and molecular-dynamics adapters (e.g. GROMACS)
- Scientific input/output validation
- Provenance, reproducibility, and scientific audit records
- OSMR benchmark workflow and evaluation
- Integration coordination and cross-subsystem quality

## Joint ownership
Both leads review and agree:
- shared Pydantic contracts and schema versioning;
- package boundaries and architecture decisions;
- permissions, approval policy, sandbox threat model;
- artifact and report interfaces;
- integration and end-to-end testing;
- release criteria and external scientific claims.

## Working rules
- Each lead works on a separate focused branch.
- Do not edit another lead's owned subsystem without coordinating.
- Contract changes are proposed explicitly and reviewed jointly.
- Keep progress logs current in `project-management/progress/`.
- A branch is not integrated merely because it runs locally; tests, provenance, security, and interface compatibility are required.
- The repository is the source of truth. Separate chat sessions should reference these files rather than inventing parallel specifications.
