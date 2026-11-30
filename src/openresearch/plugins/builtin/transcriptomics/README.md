# Transcriptomics plugin

- Stable ID: `openresearch.transcriptomics`
- Reuses `GeoClient`, `inspect_geo_series_matrix`, `run_deseq2`, and `run_enrichr` through existing API services.
- Namespaced discovery route: `GET /geo/search`.
- GEO download, Series Matrix inspection, PyDESeq2 and Enrichr continue to use the existing run/step routes. They are not copied into this plugin because those routes own approval binding, artifact persistence and input validation.
- DESeq2 requires researcher-supplied non-negative integer raw counts, matched sample metadata, distinct condition/reference groups, and at least two biological replicates per group. GEO Series Matrix inspection does not prove raw-count suitability.
- Enrichr transmits gene identifiers externally and requires explicit approval.

## Integration dependency

The core registrar is not implemented on the shared base. Workstream 01 must confirm registration entrypoint behavior before this router can be activated. The frontend continues to call the existing approval-gated run/step routes for download and analysis; do not move or duplicate their approval checks.
