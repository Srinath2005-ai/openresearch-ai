# Scientific plugin frontend integration seam

This directory contains the four Workstream 05 React feature slices. They intentionally do not edit
`App.tsx`, the shared API client, the frontend registry, or extension-slot components.

## Host props

The React host should pass the selected research-case ID to every feature:

- `LiteraturePlugin({ researchId })`
- `TranscriptomicsPlugin({ researchId, runId, stepId })`
- `ProteinAnalysisPlugin({ researchId, runId, stepId })`
- `ReportGenerationPlugin({ researchId, runId })`

The existing prototype uses `research_id` for its case scope; the host must map its active project scope
to that ID until the core project contract is finalized. Run and step IDs must come from the active,
matching research plan. The plugin components do not maintain a competing active-project state.

The backend core registrar and frontend host/slot interfaces are not yet present on the common base
commit. Workstream 01 must confirm how a router factory is attached to `PluginRegistrar`; Workstream 02
must confirm contribution metadata and exact host props. Until then, each backend manifest points at
a local `create_router` adapter factory, and each UI API client first tries the agreed plugin route and
falls back on HTTP 404 to the existing stable API endpoint.

## Existing API compatibility

PubMed, GEO search, UniProt and AlphaFold lookup use namespaced plugin endpoints with legacy route
fallbacks. Existing approval-gated GEO download/inspection, differential-expression, Enrichr and
AlphaFold coordinate-download endpoints are called directly and are not reimplemented. Report
generation uses the plugin namespace with a fallback to the current run report endpoint.

There is no React component-test runner in the current frontend package. Feature-level manual test
matrices are kept beside each component; add automated component tests when the frontend platform
workstream establishes its test harness.
