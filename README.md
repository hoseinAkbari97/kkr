# Konkoor Platform

Multi-tenant educational platform for Konkoor (Iranian university entrance exam)
preparation: curriculum-aligned drills, a "Mistake Vault" of wrong answers, and
spaced-repetition review, delivered primarily through the Bale messenger.

> **Status: Phase 5 complete.** The repository contains the monorepo scaffold,
> local infrastructure, the full database schema, the Bale gateway
> (credentials, webhook with update deduplication, Mini App login), the learning
> engines (SM-2 scheduler, Mistake Vault with review logging, S3 pre-signed
> uploads, and active-recall drills with answer grading and auto-capture), the
> React/Vite Mini App frontend with its Vitest suite, and the teacher tooling:
> cohort-weakness analytics, a drill-authoring panel, and an ARQ worker that
> sends daily Bale review reminders.

---

## Stack

| Layer | Technology |
| --- | --- |
| API | FastAPI + Uvicorn (ASGI) |
| Database | PostgreSQL 16 (`asyncpg`, SQLAlchemy 2.0 async ORM) |
| Migrations | Alembic |
| Cache / queue broker | Redis 7 (`arq` worker + webhook/reminder idempotency) |
| Object storage | S3-compatible (MinIO/Silo) via `boto3` |
| Config | `pydantic-settings` (`.env`) |
| Security | `cryptography` (Fernet) + `PyJWT` (HS256 access tokens) |
| Tests | pytest + pytest-asyncio |
| Packaging | `uv` + `pyproject.toml` (hatchling) |

## Repository layout

```text
.
├── docker-compose.yml          # Postgres, Redis, S3 storage, bucket bootstrap
├── Makefile                    # Shortcuts for the commands below
├── .env.example                # Environment template (copy to .env)
├── backend/
│   ├── app/
│   │   ├── main.py             # FastAPI app, router mounting, /health
│   │   ├── api/
│   │   │   ├── deps.py         # Bearer auth + require_role dependencies
│   │   │   ├── auth.py         # Mini App login and /me
│   │   │   ├── curriculum.py   # Curriculum nodes and nested tree
│   │   │   ├── drills.py       # Drill authoring, submission, auto-capture
│   │   │   ├── media.py        # S3 pre-signed upload URLs
│   │   │   ├── mistakes.py     # Mistake Vault, due queue, SM-2 reviews
│   │   │   └── webhooks.py     # Per-tenant Bale webhook
│   │   ├── core/
│   │   │   ├── config.py       # pydantic-settings Settings
│   │   │   ├── database.py     # engine, session factory, Base, get_db
│   │   │   └── security.py     # Fernet, JWT, initData verification
│   │   ├── models/             # SQLAlchemy 2.0 models (7 tables)
│   │   └── services/
│   │       ├── bale_client.py  # Async Bale Bot API client
│   │       ├── srs.py          # Pure SM-2 scheduler
│   │       └── storage.py      # S3 pre-signed upload/download URLs
│   ├── alembic/                # Async migration environment
│   ├── scripts/
│   │   ├── seed.py             # Idempotent tenant + curriculum seed
│   │   └── configure_tenant_bot.py  # Set a tenant's bot credentials
│   ├── tests/                  # Schema + health integration tests
│   ├── pyproject.toml
│   └── uv.lock
├── frontend/                   # React + Vite + TypeScript Mini App
└── docs/
    ├── ARCHITECTURE.md
    ├── URL_CATALOGUE.md
    ├── SESSION_NOTES.md
    └── ...
```

## Prerequisites

- Docker Engine 24+ with Compose v2 (`docker compose`)
- Python 3.12+ (developed and tested on 3.14)
- [`uv`](https://docs.astral.sh/uv/) (recommended) or plain `venv` + `pip`

## Quick start

```bash
# 1. Environment
cp .env.example .env

# 2. Infrastructure (Postgres :5432, Redis :6379, S3 :9000 / console :9001)
docker compose up -d
docker compose ps          # wait for all three services to be "healthy"

# 3. Backend dependencies
cd backend
uv sync                    # or: python -m venv .venv && source .venv/bin/activate && pip install -e .

# 4. Schema
alembic upgrade head

# 5. Seed data (idempotent — safe to repeat)
python scripts/seed.py

# 6. (optional) give the default tenant a Bale bot so Mini App login works
python scripts/configure_tenant_bot.py --tenant-slug default \
    --bot-token "123456:AA..." --bot-username konkoor_bot \
    --webhook-secret "$(openssl rand -hex 24)"

# 7. Run
uvicorn app.main:app --reload --port 8000
```

Then check readiness:

```bash
curl -fsS http://localhost:8000/health
# {"status":"ok","service":"Konkoor","environment":"development",
#  "checks":{"database":"ok","redis":"ok"}}
```

Interactive API docs: <http://localhost:8000/docs>.

## Frontend (Bale Mini App)

The React 19 + Vite + TypeScript app lives in `frontend/`. It is RTL/Persian,
renders LaTeX with KaTeX, and includes a standalone web app manifest.

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173/?tenant=default
npm run test     # Vitest + Testing Library in jsdom
npm run build    # tsc -b + Vite production bundle
```

`src/lib/api.ts` uses `VITE_API_BASE_URL` when set, otherwise
`http://localhost:8000`. In development Vite proxies `/api` to the local
backend. When the app is opened inside Bale, the `initData` string is exchanged
for a JWT and stored in `sessionStorage`; outside Bale, an explicit local dev
login screen is shown.

## Authentication

Bale Mini App users authenticate in three steps:

1. The Mini App sends the raw `initData` string it received from Bale to
   `POST /api/v1/auth/bale-miniapp` together with the tenant slug.
2. The backend decrypts that tenant's bot token, verifies the HMAC-SHA256
   signature over the sorted `initData` fields, and rejects stale data
   (`auth_date` older than `INIT_DATA_MAX_AGE_SECONDS`, 30 s future skew).
3. On success it upserts the user for `(tenant_id, bale_user_id)` and returns a
   JWT plus the user profile. `GET /api/v1/auth/me` accepts that token as
   `Authorization: Bearer <token>`.

Webhooks are registered per tenant at `/webhooks/bale/{tenant_id}`. When
`tenants.bale_webhook_secret` is set, Bale must send it back in
`X-Bale-Bot-Api-Secret-Token` (or `?secret=`); mismatches get 403. A `/start`
message creates the tenant-local user and replies with an inline button that
opens the Mini App. Everything else is acknowledged with `{"ok": true}` so Bale
stops retrying.

Bot tokens are **never stored in plaintext**: they are encrypted with
`TOKEN_ENCRYPTION_KEY` before being written to `tenants.bale_bot_token_encrypted`.
Use `backend/scripts/configure_tenant_bot.py` to set them.

## Learning engines

- **Drills** (`/api/v1/drills`): teachers and admins author drills, publish
  them, and append items. Students only see published drills in their tenant,
  and the student detail response **never includes `solution_json`**. Submitting
  an answer grades it server-side for `mcq`, `true_false_trap`, `fill_blank`
  (Persian/Arabic character folding) and `diagram_label`.
- **Mistake Vault** (`/api/v1/mistakes`): manual photo cards, a due queue
  (`next_review_at IS NULL OR <= now`, nulls first) and SM-2 reviews that write
  an immutable `review_logs` row in the same transaction. Every query is scoped
  to the caller's tenant **and** student ID.
- **Auto-capture**: a wrong drill answer creates one `drill_auto` card per drill
  item; a later wrong answer resets its repetition state so it becomes due
  immediately instead of duplicating the card.
- **Media** (`/api/v1/media/presign-upload`): returns a 5-minute PUT URL and a
  tenant-scoped object key (`tenants/{tenant}/users/{user}/mistakes/...` for
  photos, `tenants/{tenant}/drills/...` for assets). Drill assets require a
  teacher/admin role. Stored keys are validated against the caller's prefix.
- **Curriculum** (`/api/v1/curriculum/nodes` and `/tree`): read-only access to
  the shared syllabus.

## Teacher tools and background jobs

- **Drill authoring** (`/teacher/drills`): teachers and admins get a form to
  create drills, pick a curriculum node, publish/unpublish, and append items
  (`mcq`, `true_false_trap`, `fill_blank`, `diagram_label`) with a live KaTeX
  preview and optional diagram upload. The full catalogue, drafts included, is
  served by `GET /api/v1/drills/manage`; items can be removed with
  `DELETE /api/v1/drills/{drill_id}/items/{item_id}`.
- **Cohort weakness** (`/teacher/analytics`): `GET
  /api/v1/analytics/cohort-weakness` groups the tenant's Mistake Vault cards by
  curriculum node and returns total/due mistakes, affected students, average
  ease factor and an error-tag breakdown. The UI renders an RTL heatmap with
  severity colours. Both surfaces are teacher/admin-only and tenant-isolated.
- **Daily reminders** (`app/workers/arq_worker.py`): an ARQ cron job runs daily
  at 06:00 UTC. For every active tenant with a bot token, it messages each
  student who has due review cards with a Persian count and an inline button to
  the Mini App review queue. Duplicate deliveries are prevented with Redis
  `SET NX EX` keys; a blocked user is logged and skipped.
- **Webhook deduplication**: when a Bale update carries an integer `update_id`,
  the webhook claims `webhook:bale:{tenant_id}:{update_id}` in Redis for 24
  hours. A redelivered update returns `{"ok": true, "duplicate": true}` without
  creating users or sending messages again.

See [`docs/URL_CATALOGUE.md`](docs/URL_CATALOGUE.md) for every path and
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the scheduling rules.

## Common commands

All backend commands are run from `backend/` with the virtualenv active (or via
`uv run`). A `Makefile` at the repository root wraps these.

| Task | Command |
| --- | --- |
| Start infrastructure | `make up` |
| Stop infrastructure | `make down` |
| Tail service logs | `make logs` |
| Apply migrations | `make migrate` |
| Create a migration | `cd backend && alembic revision --autogenerate -m "message"` |
| Verify models match DB | `cd backend && alembic check` |
| Roll back everything | `cd backend && alembic downgrade base` |
| Seed reference data | `make seed` |
| Configure a tenant's bot | `cd backend && python scripts/configure_tenant_bot.py --tenant-slug default --bot-token ...` |
| Run tests | `make test` |
| Run dev server | `make dev` |
| Run the ARQ reminder worker | `make worker` |
| Health check | `make health` |
| Frontend dev server | `cd frontend && npm run dev` |
| Frontend unit tests | `cd frontend && npm run test` |
| Frontend production build | `cd frontend && npm run build` |

## Configuration

Every setting lives in `.env` (git-ignored); `.env.example` is the template and
is the source of truth for names. Settings are loaded by
`backend/app/core/config.py` from the repository root `.env` (then
`backend/.env` as a fallback).

| Variable | Purpose | Local default |
| --- | --- | --- |
| `DATABASE_URL` | asyncpg URL for app, Alembic and tests | `postgresql+asyncpg://konkoor:konkoor@localhost:5432/konkoor` |
| `REDIS_URL` | cache / general Redis DB | `redis://localhost:6379/0` |
| `ARQ_REDIS_URL` | background worker queue DB (also used by webhook/reminder idempotency) | `redis://localhost:6379/1` |
| `S3_ENDPOINT_URL` | S3 API used by the backend | `http://localhost:9000` |
| `S3_PUBLIC_ENDPOINT_URL` | base URL used for browser-facing media links | `http://localhost:9000` |
| `S3_BUCKET_NAME` | media bucket, created by `minio-init` (`S3_BUCKET` still accepted) | `konkoor-media` |
| `TOKEN_ENCRYPTION_KEY` | Fernet key used to encrypt per-tenant bot tokens at rest | *(empty — required for bot features)* |
| `JWT_SECRET_KEY` | HMAC secret for Mini App access tokens | `dev-insecure-change-me` |
| `JWT_ALGORITHM` | JWT signing algorithm | `HS256` |
| `JWT_EXPIRE_MINUTES` | Access-token lifetime in minutes | `1440` |
| `BALE_API_BASE_URL` | Bale Bot API base | `https://tapi.bale.ai` |
| `MINI_APP_BASE_URL` | Public Mini App URL used in the `/start` button | `https://app.example.com` |
| `INIT_DATA_MAX_AGE_SECONDS` | Maximum accepted age of Bale `initData` | `300` |

**Never commit `.env`.** Generate a production `TOKEN_ENCRYPTION_KEY` with:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

## Data model

Seven tables, all with UUID primary keys and UTC timestamps. Multi-tenancy is
enforced by a `tenant_id` foreign key on every tenant-owned row.

| Table | Purpose |
| --- | --- |
| `tenants` | Workspace/organization. Holds the encrypted Bale bot token, bot username and webhook secret. The seeded `default` tenant is the B2C entry point (`is_default_b2c = true`). |
| `users` | Students, teachers and admins, created on first Mini App login or first `/start`. A Bale account is unique **per tenant** only when `bale_user_id` is set. |
| `curriculum_nodes` | Shared, self-referencing curriculum tree: major → grade → subject → chapter → subtopic. |
| `drills` | Teacher-authored question sets attached to a curriculum node. |
| `drill_items` | Individual questions. `prompt_json` / `solution_json` hold structured JSONB (text, LaTeX, options, image keys). |
| `mistake_cards` | The Mistake Vault. One row per wrong answer, carrying SM-2 state. |
| `review_logs` | Immutable audit trail of SRS reviews and their quality rating. |

Key invariants:

- Partial unique index `(tenant_id, bale_user_id) WHERE bale_user_id IS NOT NULL`
  — many users may exist without a linked Bale account.
- `drill_items.drill_id` and `review_logs.mistake_card_id` cascade on delete.
- `review_logs.quality_rating` is constrained to `0..5`.
- `mistake_cards` ships SM-2 defaults: `ease_factor = 2.5`, `interval_days = 0`,
  `repetitions = 0`; `next_review_at IS NULL` means "never scheduled → due now".
- Enums are native PostgreSQL enums that store lowercase values.

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the full column-level schema.

## Tests

```bash
cd backend
pytest            # requires the compose stack to be running and migrated

cd ../frontend
npm run test      # Vitest + Testing Library (jsdom), no backend required
```

Coverage (52 backend tests): schema constraints and cascades, `/health`, the Bale
gateway (Fernet, `initData`, Mini App login, webhook secrets), the SM-2 engine
(ratings 0–5, ease floor, interval progression, lapse reset), a live S3
pre-signed upload/download round-trip, tenant/role isolation, solution leakage,
answer grading, Mistake Vault due queue/review logs and auto-capture/reset.

The frontend suite covers the `MathText` LaTeX/RTL renderer, `initData` → JWT
authentication and the dev fallback screen, drill submission with solution and
Mistake Vault auto-capture feedback, and the SM-2 review queue advancing through
due cards to the empty state.

Tests use a per-test transaction with savepoint rollback, so they leave no rows
behind — but the schema must already exist (`alembic upgrade head`).

## Troubleshooting

| Symptom | Cause / fix |
| --- | --- |
| `docker compose up` fails on port bind | Something else owns 5432/6379/9000. Check `docker compose ps` and `ss -ltnp`. |
| Port 8000 in use when starting uvicorn | Pick a free port: `make dev PORT=8010` (or pass `--port 8010` directly). |
| Compose shows a different storage image | Upstream MinIO community images were withdrawn in Sept 2026; the stack uses the maintained drop-in fork `pgsty/silo`, which keeps the same S3 API, env vars and on-disk format. |
| `ModuleNotFoundError: No module named 'app'` | Run from `backend/`; pytest already sets `pythonpath = ["."]`, so this only happens when invoking Python from elsewhere. |
| `/health` returns 503 | Postgres or Redis is down/unreachable — the response body names the failing check. |
| Migrations pick up no changes | Import the model in `app/models/__init__.py` so `Base.metadata` sees it. |
| Mini App login returns 401 | `initData` is stale (default 5 min), signed for a different bot token, or the server clock differs by more than 30 s. |
| Mini App login returns 400 | The tenant has no bot token, or `TOKEN_ENCRYPTION_KEY` changed and the stored ciphertext can no longer be decrypted — re-run `configure_tenant_bot.py`. |
| Webhook returns 403 | Bale did not send the tenant's `X-Bale-Bot-Api-Secret-Token`; re-register the webhook with the current secret. |
| Presign upload returns 503 | The S3 endpoint or credentials are wrong; verify `S3_*` settings and that `konkoor-media` exists. |
| Upload URL returns 403 on PUT | The `Content-Type` header sent to S3 must match the one used to sign the URL. |

## Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — layering, tenancy, schema, conventions
- [`docs/URL_CATALOGUE.md`](docs/URL_CATALOGUE.md) — every repository, service and endpoint URL
- [`docs/SESSION_NOTES.md`](docs/SESSION_NOTES.md) — build log, verification evidence, next steps
- [`CONTRIBUTING.md`](CONTRIBUTING.md) — workflow and code conventions
- [`CHANGELOG.md`](CHANGELOG.md) — release history

## Roadmap

- **Phase 1 — done:** monorepo, infrastructure, schema, migrations, seed, health checks.
- **Phase 2 — done:** encrypted bot tokens, Bale API client, multi-tenant webhook ingestion, Mini App `initData` authentication and JWT dependencies.
- **Phase 3 — done:** SM-2 engine, Mistake Vault and reviews, S3 pre-signed uploads, drill authoring/submission with auto-capture.
- **Phase 4 — done:** React/Vite/TypeScript Mini App (auth, drills, review queue, Mistake Vault), KaTeX rendering, web manifest, Vitest/Testing Library suite.
- **Phase 5 — done:** teacher drill management, cohort-weakness analytics,
  role-gated teacher UI, webhook update deduplication and the ARQ daily Bale
  reminder worker. Production deployment remains out of scope.
