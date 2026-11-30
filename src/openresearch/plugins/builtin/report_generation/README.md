# Report Generation plugin

- Stable ID: `openresearch.report_generation`
- Reuses `build_research_report`, the existing evidence/execution stores and `ArtifactWorkspace`.
- Namespaced route: `POST /runs/{run_id}/generate`.
- Report contents preserve evidence source identifiers and locators, review state, run/step status, approval history, artifact IDs/checksums and stated limitations.
- The output is a template synthesis of persisted records, not an automatically validated scientific paper or a new analysis.

## Integration dependency

The core registrar is not implemented on the shared base. Workstream 01 must confirm router-factory handling before this route can be registered. The frontend falls back to the existing `POST /api/v1/research/runs/{run_id}/report` endpoint until then.
