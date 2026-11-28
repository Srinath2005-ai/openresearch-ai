# API subsystem

FastAPI is the HTTP boundary for OpenResearch AI.

## Implemented

- GET /health reports API availability, LLM configuration, and whether scientific execution is enabled.
- POST /api/v1/research/plans validates a ResearchRequest and returns a Pydantic-validated ResearchPlan from the configured model adapter.
- GET /docs exposes the generated local OpenAPI documentation.

The initial API is local-development only. It has no authentication, project persistence, file upload, approval workflow, or scientific tool execution yet.

Keep model logic in agents/llm modules and scientific logic in registered tools/workflows. Do not add direct shell execution to routes.
