# Frontend

React 19 + TypeScript + Vite + Tailwind v4, talking to the FastAPI backend through a typed client
generated from its OpenAPI schema.

## Run

```bash
npm install
npm run dev        # http://localhost:5173; /api and /health proxy to VITE_API_PROXY (default :8000)
```

## Checks

```bash
npm run typecheck  # tsc -b
npm run lint       # oxlint
npm test           # vitest + Testing Library (jsdom)
npm run build      # production build into dist/
```

## Regenerate API types

Run after changing backend schemas or routes (needs `uv` for the backend export):

```bash
npm run gen:api    # exports openapi.json from FastAPI, then regenerates src/api/schema.d.ts
```

## Layout

```
src/
  api/          schema.d.ts (generated), client.ts (auth + refresh), errors.ts, types.ts
  app/          router (lazy routes), ProtectedRoute, query client
  components/   ui/ primitives and layout/AppLayout
  features/     auth, users, accounts, contacts, leads, pipeline, activities, tasks,
                notifications, dashboard, settings
  lib/          formatting, permissions, small helpers
  stores/       session store (access token in memory only)
```

## Docker

`Dockerfile` builds the app with Node and serves `dist/` from nginx on port 8080. `nginx.conf`
proxies `/api` and `/health` to the `backend` service and falls back to `index.html` for client
routes.
