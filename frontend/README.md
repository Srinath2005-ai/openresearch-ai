# OpenResearch AI — React frontend

The primary product UI is React + TypeScript + Vite. The existing Streamlit UI remains available while React feature parity is developed.

## Requirements

- Node.js 20.19+ or 22.12+
- npm 10+
- FastAPI backend running at `http://127.0.0.1:8000`

## Install and run

From the repository root:

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`.

The Vite development server proxies `/api/*` and `/health` to FastAPI. This keeps browser requests same-origin and avoids adding permissive CORS settings to the backend.

Run frontend checks:

```bash
npm run typecheck
npm run build
```

## Production deployment

Build the static bundle with `npm run build`. Serve `dist/` behind the same origin as FastAPI, or configure a reverse proxy so `/api/*` and `/health` reach the backend. Do not expose the current unauthenticated prototype to the public internet.

## Migration policy

Do not remove the Streamlit application until React has tested parity for project/case management, conversation, research planning, literature discovery, evidence review, dataset workflows, reports and artifact downloads.
