# SELAH

SELAH is an English-Arabic workspace for call-center supervisors to monitor quality, review recordings, manage guidance documents, and export reports.

## Run & Operate

- `pnpm --filter @workspace/api-server run dev` — run the API server (port 5000)
- `pnpm run typecheck` — full typecheck across all packages
- `pnpm run build` — typecheck + build all packages
- `pnpm --filter @workspace/api-spec run codegen` — regenerate API hooks and Zod schemas from the OpenAPI spec
- `pnpm --filter @workspace/db run push` — push DB schema changes (dev only)
- Required env: `DATABASE_URL` — Postgres connection string

## Stack

- pnpm workspaces, Node.js 24, TypeScript 5.9
- Frontend: React, TypeScript, Vite, Tailwind CSS
- Charts: Recharts; icons: Lucide React
- API server and shared database packages are scaffolded but are not required by the current local-data prototype.

## Where things live

- `artifacts/call-center-qa/src/App.tsx` — dashboard routes, local sample data, and page interactions
- `artifacts/call-center-qa/src/index.css` — shared dashboard styling, colors, and RTL behavior
- `artifacts/call-center-qa` — runnable web app

## Architecture decisions

- The first version uses realistic browser-local sample data; audio/document additions are not persisted across reloads.
- The web app is the only artifact required for this product; the API and database remain untouched.

## Product

Six core views: supervisor overview, audio upload, call logs, call detail and QA review, knowledge-base management, and report export. English and Arabic modes are included.

## User preferences

- Match the supplied six-screen reference closely; do not modernize, simplify, or replace its visual style.

## Gotchas

_Populate as you build — sharp edges, "always run X before Y" rules._

## Pointers

- See the `pnpm-workspace` skill for workspace structure, TypeScript setup, and package details
