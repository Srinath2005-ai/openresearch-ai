# Literature Search plugin

- Stable ID: `openresearch.literature_search`
- Capabilities: `literature.pubmed.search`, `literature.pubmed.abstract`
- Reuses: `PubMedClient` and the existing PubMed response contracts.
- Namespaced routes when mounted by core: `GET /search`, `GET /{pmid}/abstract`.
- Search results are metadata candidates. Abstract retrieval is abstract-only; no full-text access is claimed.
- Source identifier is PMID; retrieval timestamps are supplied by the existing abstract contract.

## Integration dependency

The current core-framework branch does not yet expose `PluginRegistrar`. `plugin.py:create_router` is a router-factory seam, not a guessed registrar implementation. Workstream 01 must confirm the registrar's supported router-factory/entrypoint handling and mount this router under `/api/v1/plugins/openresearch.literature_search`. The frontend adapter currently falls back to the stable legacy PubMed paths until namespaced registration exists.
