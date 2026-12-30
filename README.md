# FlowForge — Visual Workflow Automation SaaS

FlowForge is a full-stack, production-minded visual workflow automation platform inspired by n8n, Zapier, and Linear. Build multi-branch workflows on an interactive drag-and-drop canvas, manage encrypted credentials, run workflows manually, via signed webhooks, or on cron schedules, and monitor execution telemetry in real time over WebSockets.

## Key Features

- **Authentication & Workspace Isolation** — Argon2 password hashing, JWT access + rotated refresh tokens, protected routes, strict workspace-level authorization on every API and WebSocket channel.
- **Visual Workflow Builder (`@xyflow/react`)** — Drag-and-drop node library, custom category-styled node cards, dynamic branching handles (`If / Else` True/False, `Switch` rules + Default), undo/redo (`Ctrl+Z` / `Ctrl+Shift+Z`), mini-map, zoom/pan, fit view, keyboard save (`Ctrl+S`), DAG validation popover, and live node status indicators.
- **12 Executable Node Types**
  - **Triggers:** Manual Trigger, Webhook Trigger (with optional HMAC-SHA256 signature verification & rate limiting), Scheduled Trigger (background cron scheduler via `croniter`).
  - **Logic:** If / Else (11 operators), Switch (multi-case router + default), Merge (`combine_objects`, `append`, `first_available`).
  - **Actions:** HTTP Request (real `httpx` client with strict SSRF protection & hop-by-hop redirect validation), Email (real SMTP via workspace credential or env config), Notification (persisted in-app alerts pushed over WebSocket), Delay (safe bounded sleep up to 60s).
  - **Data Transformation:** Set Variable, Transform Data (declarative pipeline: `trim`, `uppercase`, `lowercase`, `pick`, `omit`, `rename`, `split`, `join`, `flatten`, `to_number`, `to_string`, `json_parse`).
- **Real-Time Execution Monitoring** — Workspace-scoped authenticated WebSocket channel broadcasting `execution_started`, `node_running`, `node_completed`, `node_skipped`, `node_failed`, `execution_completed`, `execution_failed`, and `notification_created`.
- **Execution History & Retry** — Filterable history table, node-by-node input/output/error inspector, filterable redacted logs, and one-click retry for failed or timed-out runs.
- **Encrypted Credentials Vault** — Fernet symmetric encryption at rest, masked previews only (`Bearer ••••abcd`), zero secret exposure in API responses or logs, backend-only injection into nodes.
- **Workflow Templates** — 5 ready-to-use templates (Webhook to HTTP Request, Scheduled API Fetch, Conditional Notification, Data Transformation Pipeline, Multi-Branch Event Router) with step previews and one-click instantiation.
- **Live Dashboard & Settings** — Real PostgreSQL-backed KPI metrics, 14-day Recharts area chart, activity feed, dark/light theme, compact sidebar, workspace timeout/timezone settings, and password rotation.

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React 18, TypeScript (strict), Vite, Tailwind CSS, `@xyflow/react`, Zustand, TanStack Query, Axios, React Hook Form, Zod, Recharts, Lucide React, Sonner |
| **Backend** | Python 3.12+/3.14, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, PostgreSQL (`psycopg` v3), PyJWT, Argon2 (`argon2-cffi`), Cryptography (Fernet), HTTPX, `croniter`, WebSockets |
| **Testing** | Pytest + HTTPX (`TestClient`), Vitest + React Testing Library, Playwright E2E |
| **Deployment** | Docker, Docker Compose, Nginx |

## Architecture Overview

```mermaid
flowchart LR
    UI["React 18 + TypeScript + @xyflow/react"]
    REST["FastAPI REST API<br/>(JWT + Refresh Rotation)"]
    TICKET["POST /api/ws/ticket<br/>(Single-use 30s Ticket)"]
    WS["WebSocket /api/ws/executions<br/>(Workspace-scoped Telemetry)"]
    ENGINE["DAG Workflow Engine<br/>(12 Safe Nodes + SSRF Guard)"]
    SCHED["Background Cron Scheduler<br/>(croniter)"]
    DB[("PostgreSQL 18<br/>(SQLAlchemy 2.x + Alembic)")]
    EXT["External HTTP / SMTP"]

    UI -->|"Bearer JWT"| REST
    UI -->|"1. Request Ticket"| TICKET
    TICKET -->|"2. Connect ?ticket="| WS
    REST --> ENGINE
    SCHED --> ENGINE
    ENGINE -->|"Live Node Events"| WS
    ENGINE -->|"SSRF-checked + 2 MiB cap"| EXT
    REST --> DB
    ENGINE --> DB
    SCHED --> DB
```

## Repository Structure

```text
flowforge/
├── backend/
│   ├── alembic/                  # Alembic config & initial schema migration
│   │   └── versions/
│   ├── app/
│   │   ├── api/                  # REST routes (auth, workflows, executions, credentials, dashboard, webhooks, ws)
│   │   ├── core/                 # Config, JWT/Argon2 security, Fernet encryption, log redaction, DB engine
│   │   ├── models/               # SQLAlchemy 2.x ORM models
│   │   ├── schemas/              # Pydantic v2 request/response schemas
│   │   ├── services/             # Workflow templates & cron scheduler
│   │   ├── websocket/            # Workspace-scoped WebSocket connection manager
│   │   ├── workflow_engine/      # Registry, DAG validator, safe expressions, SSRF HTTP guard, executors, engine
│   │   └── main.py               # FastAPI app entrypoint & lifespan
│   ├── tests/                    # Pytest integration & security tests
│   ├── Dockerfile
│   ├── alembic.ini
│   ├── pytest.ini
│   └── requirements.txt
├── frontend/
│   ├── e2e/                      # Playwright end-to-end tests
│   ├── src/
│   │   ├── components/           # UI primitives, Logo, NodeIcon
│   │   ├── features/workflows/   # FlowNode, NodePalette, NodeConfigDrawer
│   │   ├── hooks/                # useExecutionSocket (reconnect + heartbeat)
│   │   ├── layouts/              # AppLayout (sidebar, header, notifications popover)
│   │   ├── pages/                # Login, Register, Dashboard, Workflows, Editor, Executions, Credentials, Templates, Settings
│   │   ├── services/             # Axios client with automatic JWT refresh
│   │   ├── stores/               # Zustand auth, theme, and editor (undo/redo) stores
│   │   ├── styles/               # Tailwind CSS theme tokens (light & dark)
│   │   ├── test/                 # Vitest unit & component tests
│   │   ├── types/                # Shared TypeScript interfaces
│   │   └── utils/                # Formatting, error extraction, styling helpers
│   ├── Dockerfile
│   ├── nginx.conf
│   ├── package.json
│   ├── playwright.config.ts
│   ├── vite.config.ts
│   └── vitest.config.ts
├── docker-compose.yml
├── .env.example
└── README.md
```

## Database Design

Normalized PostgreSQL schema managed with Alembic (`0001_initial_schema`):

- `users` — Account credentials (Argon2 hash), profile, appearance & notification preferences
- `refresh_tokens` — SHA-256 hashed refresh tokens with expiration and rotation revocation
- `workspaces` — Isolated tenant workspace with timezone and execution timeout defaults
- `workspace_members` — User-to-workspace membership & role (`owner`, `admin`, `member`)
- `workflows` — Workflow metadata, JSON graph definition, version number, webhook path/secret, cron schedule
- `workflow_versions` — Immutable snapshot history of saved workflow definitions
- `credentials` — Workspace-scoped Fernet-encrypted JSON secrets with non-sensitive `masked_preview`
- `workflow_executions` — Execution runs with trigger type, status, input/output payloads, timing, retry lineage
- `node_execution_results` — Per-node execution status, inputs, outputs, errors, timing, order
- `execution_logs` — Redacted structured execution logs indexed by execution
- `notifications` — In-app workspace alerts generated by Notification nodes

## Local Development Setup

### Option 1: Docker Compose (Recommended)

```bash
cp .env.example .env
# Edit .env with strong values for POSTGRES_PASSWORD, JWT_SECRET_KEY, and CREDENTIALS_ENCRYPTION_KEY
docker compose up --build
```

- Frontend: `http://localhost:3000`
- Backend API Docs: `http://localhost:8000/api/docs`

### Option 2: Manual Local Setup

#### 1. PostgreSQL Setup

Create a dedicated non-superuser application role and database:

```sql
CREATE ROLE flowforge_app WITH LOGIN PASSWORD 'change_me_strong_db_password';
CREATE DATABASE flowforge OWNER flowforge_app;
GRANT ALL PRIVILEGES ON DATABASE flowforge TO flowforge_app;
```

#### 2. Generate Environment Keys

```bash
python -c "import secrets; print('JWT_SECRET_KEY=' + secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print('CREDENTIALS_ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
```

Copy `backend/.env.example` to `backend/.env` and fill in `DATABASE_URL`, `JWT_SECRET_KEY`, and `CREDENTIALS_ENCRYPTION_KEY`.

#### 3. Backend Setup & Migrations

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

#### 4. Frontend Setup

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

Open `http://localhost:5173`.

## API Overview

Interactive OpenAPI docs are available at `GET /api/docs`.

- **System:** `GET /api/health`
- **Auth & Settings:** `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/refresh`, `POST /api/auth/logout`, `GET /api/auth/me`, `PUT /api/auth/me`, `POST /api/auth/change-password`, `PUT /api/auth/workspace`
- **Node Library:** `GET /api/nodes/catalog`
- **Workflows:** `GET/POST /api/workflows`, `GET/PUT/DELETE /api/workflows/{id}`, `POST /api/workflows/{id}/duplicate`, `POST /api/workflows/{id}/validate`, `POST /api/workflows/{id}/activate`, `POST /api/workflows/{id}/deactivate`, `POST /api/workflows/{id}/execute`
- **Executions:** `GET /api/executions`, `GET /api/executions/{id}`, `GET /api/executions/{id}/logs`, `POST /api/executions/{id}/retry`
- **Credentials:** `GET/POST /api/credentials`, `PUT/DELETE /api/credentials/{id}`
- **Dashboard & Notifications:** `GET /api/dashboard/stats`, `GET /api/dashboard/activity`, `GET /api/notifications`, `POST /api/notifications/{id}/read`, `POST /api/notifications/read-all`
- **Templates:** `GET /api/templates`, `POST /api/templates/{id}/use`
- **Webhooks:** `POST|GET|PUT /api/webhooks/{webhook_path}` (1 MiB body limit, optional HMAC-SHA256 + `X-FlowForge-Timestamp` replay protection)
- **WebSockets:** `POST /api/ws/ticket` (issues 30s single-use opaque ticket) → `WS /api/ws/executions?ticket=<one-time-ticket>`

## Security Architecture

- **Short-Lived One-Time WebSocket Tickets:** Long-lived JWT access tokens are never passed in WebSocket query strings. Clients request a 30-second, single-use opaque ticket via `POST /api/ws/ticket` (hashed with SHA-256 in memory, bound to `user_id` and `workspace_id`, rejected on reuse/expiry/revocation).
- **No Arbitrary Code Execution:** All expressions use safe recursive dictionary/list path lookup (`{{input.field}}`), never `eval`/`exec` or shell commands.
- **SSRF Protection & Response Cap:** Outbound HTTP requests block loopback, private RFC1918, link-local, cloud metadata (`169.254.169.254`, `metadata.google.internal`), reserved/multicast IPs, non-HTTP(S) schemes, validate every redirect hop, and enforce a **2 MiB response size limit**.
- **Credential Encryption & Redaction:** Secrets are encrypted using Fernet at rest and automatically scrubbed from logs, error messages, and response payloads.
- **Webhook Protection:** **1 MiB payload cap**, optional HMAC-SHA256 signature verification (`X-FlowForge-Signature`), optional `X-FlowForge-Timestamp` replay window (5 min skew), and sliding-window per-path rate limiting.
- **Auth & Workspace Isolation:** Argon2id password hashing, JWT validation, refresh token rotation + DB revocation on logout and password change, and strict `workspace_id` scoping on every query.

## Running Tests

### Backend Unit & Security Suite (SQLite in-memory)

```powershell
# PowerShell (from repo root)
backend\.venv\Scripts\pytest.exe backend -v
```

### PostgreSQL Integration Verification (non-destructive, rolled back)

```powershell
Push-Location backend
.\.venv\Scripts\python.exe tests\verify_postgres_integration.py
Pop-Location
```

### Frontend (Vitest + TypeScript + Production Build)

```powershell
npm --prefix frontend run typecheck
npm --prefix frontend test
npm --prefix frontend run build
```

### End-to-End (Playwright)

With backend (`:8000`) and frontend (`:5173`) running:

```powershell
# Standard bundled Chromium (if installed):
npm --prefix frontend run test:e2e

# Using installed Microsoft Edge Chromium on Windows:
$env:PW_CHANNEL = "msedge"
npm --prefix frontend run test:e2e
```

## Portfolio & Technical Interview Summary

1. **Problem Solved:** Developers and ops teams need a transparent, self-hostable visual automation tool without vendor lock-in or unsafe `eval`-based scripting.
2. **Architecture:** Decoupled React/TypeScript visual studio communicating with a FastAPI REST + WebSocket backend persisted in PostgreSQL via SQLAlchemy 2.x and Alembic.
3. **Workflow Engine:** Topological DAG executor (Kahn's algorithm cycle detection) supporting 12 safe allowlisted nodes, conditional `if_else`/`switch` branch pruning, `merge`, timeouts, and persisted node-level telemetry.
4. **Real-Time Telemetry:** Workspace-scoped WebSocket streaming authenticated via single-use 30s tickets (`POST /api/ws/ticket`), preventing JWT leakage in server access logs.
5. **Security Design:** Argon2id, rotated refresh tokens, Fernet credential vault with backend-only injection & secret redaction, SSRF-guarded HTTP node with redirect checks & size caps, and HMAC + timestamp replay protection on webhooks.

## Screenshots Checklist

- [ ] Dashboard (KPI cards, 14-day execution chart, recent activity)
- [ ] Visual Workflow Editor (multi-branch DAG, live WebSocket node status, config drawer)
- [ ] Execution Detail Inspector (node timeline, JSON I/O viewer, redacted logs)
- [ ] Credentials Vault (masked previews, Fernet encryption notice)
- [ ] Templates Gallery & Preview Modal

## Current Limitations

- Single-process in-memory stores for WebSocket tickets, webhook rate limiting, and cron scheduling (replace with Redis/Celery for multi-replica production deployments).
- Email node requires real SMTP credentials or `SMTP_HOST`/`SMTP_FROM_EMAIL` env vars for external delivery.
- Dockerfiles and `docker-compose.yml` are included; container builds were not run locally because Docker CLI is not installed in this environment.

## Future Improvements

- Multi-member workspace invitation flow and RBAC UI
- Sub-workflow invocation nodes and retry/backoff policies per node
- Distributed worker queue (Celery / Redis or Temporal) for horizontal execution scaling
- Additional SaaS connector nodes (Slack, GitHub, Discord, PostgreSQL query)
- Visual workflow version diff & rollback UI
