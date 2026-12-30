# FlowForge — Build & Verification Status

Last updated: 2026-12-30

## Completed Milestones
- [x] Full-stack architecture (`backend/` FastAPI + SQLAlchemy 2.x + Alembic; `frontend/` React 18 + TypeScript + Vite + Tailwind + `@xyflow/react`)
- [x] PostgreSQL 18.7 integration verified (`flowforge` DB, `flowforge_app` role, `0001_initial_schema (head)`, all 11 tables + `alembic_version`)
- [x] WebSocket authentication hardened with 30-second, single-use opaque tickets (`POST /api/ws/ticket` → `WS /api/ws/executions?ticket=...`); raw `?token=<jwt>` rejected
- [x] Webhook security hardened with 1 MiB payload cap (`413`) and optional `X-FlowForge-Timestamp` HMAC replay window (5 min skew)
- [x] HTTP Request node hardened with 2 MiB response size cap alongside hop-by-hop SSRF validation
- [x] React `ErrorBoundary` added at app root (`frontend/src/components/ErrorBoundary.tsx`)
- [x] All 12 workflow node types verified (real logic + mocked SMTP for `email` and mocked HTTP for `http_request`)
- [x] Trigger & scheduler lifecycle verified (manual, HMAC webhook, scheduled cron deduplication)
- [x] 25/25 backend pytest tests passing (SQLite in-memory)
- [x] 7/7 live PostgreSQL 18.7 integration checks passing (transactional savepoint rollback)
- [x] 10/10 frontend Vitest tests passing
- [x] Frontend `tsc --noEmit` passing (0 errors) and `vite build` succeeding
- [x] 2/2 Playwright E2E tests passing via Microsoft Edge Chromium (`PW_CHANNEL=msedge`) including live WS ticket connection
- [x] `README.md` updated with Mermaid architecture diagram, security architecture, Windows commands, screenshots checklist, and portfolio/interview brief
- [x] `backend/.env` confirmed ignored by `.gitignore`; no secrets tracked

## Remaining Limitations
- Bundled Playwright Chromium download previously failed on this network (`cdn.playwright.dev` ECONNRESET/ENOTFOUND); E2E uses system Microsoft Edge via `PW_CHANNEL=msedge`.
- Docker CLI is not installed on this machine; Dockerfiles and `docker-compose.yml` are provided but container builds are untested locally.
- Email node requires user-supplied SMTP credentials or `SMTP_HOST`/`SMTP_FROM_EMAIL` env vars for real external delivery.
- In-memory WS ticket store, webhook rate limiter, and scheduler run single-process; multi-replica deployments should back them with Redis/Celery.
