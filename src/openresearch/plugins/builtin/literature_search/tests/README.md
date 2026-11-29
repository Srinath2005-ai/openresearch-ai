# Literature plugin test scope

The Python route tests cover metadata search and abstract retrieval, including the explicit abstract-only contract. Add host-level tests after the React plugin shell lands: initial/empty state, query validation, metadata rendering, abstract loading, 503 unavailable state, non-503 request failure, and source-link provenance. The current frontend has no component-test runner or test utilities installed, and this workstream does not edit the shared frontend package manifest.
