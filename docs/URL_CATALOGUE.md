# URL Catalogue

Canonical list of every external URL used by this project. When a port, host or
path changes, update this file in the same commit.

## Repository

| Resource | URL |
| --- | --- |
| GitHub repository | <https://github.com/hoseinAkbari97/kkr> |
| Git remote (origin, fetch/push) | `https://github.com/hoseinAkbari97/kkr.git` |
| Issues | <https://github.com/hoseinAkbari97/kkr/issues> |
| Default branch | `main` |

## Local infrastructure

Started by `docker compose up -d`. Hostnames below are for the host machine;
containers reach each other by service name (`postgres`, `redis`, `minio`).

| Service | Host URL / address | Credentials | Notes |
| --- | --- | --- | --- |
| PostgreSQL | `postgresql://localhost:5432/konkoor` | `konkoor` / `konkoor` | database `konkoor`, UTC enforced |
| PostgreSQL (async) | `postgresql+asyncpg://konkoor:konkoor@localhost:5432/konkoor` | same | value of `DATABASE_URL` |
| Redis (app) | `redis://localhost:6379/0` | none | `REDIS_URL` |
| Redis (workers) | `redis://localhost:6379/1` | none | `ARQ_REDIS_URL`; ARQ queue plus webhook/reminder idempotency keys |
| S3 API (MinIO/Silo) | <http://localhost:9000> | `minioadmin` / `minioadmin` | `S3_ENDPOINT_URL` |
| S3 console | <http://localhost:9001> | `minioadmin` / `minioadmin` | bucket/admin UI |
| S3 health probe | <http://localhost:9000/minio/health/live> | none | used by the compose healthcheck |
| Media bucket | `s3://konkoor-media` | — | created by `minio-init`, anonymous read enabled for development |
| Media object path | `http://localhost:9000/konkoor-media/<key>` | — | pattern for `S3_PUBLIC_ENDPOINT_URL` + key |

Inside the compose network the equivalents are `postgres:5432`, `redis:6379` and
`http://minio:9000`.

## Backend API (local)

Started with `uvicorn app.main:app --port 8000` from `backend/`.

| Endpoint | Method | Auth | Purpose |
| --- | --- | --- | --- |
| <http://localhost:8000/health> | `GET` | none | readiness: checks Postgres and Redis, `200` when both are ok, `503` otherwise |
| <http://localhost:8000/api/v1/auth/bale-miniapp> | `POST` | none (verified `initData`) | exchange Bale Mini App `initData` for a JWT |
| <http://localhost:8000/api/v1/auth/me> | `GET` | Bearer JWT | current user and tenant slug |
| <http://localhost:8000/api/v1/curriculum/tree> | `GET` | Bearer JWT | full curriculum tree |
| <http://localhost:8000/api/v1/curriculum/nodes?parent_id=...> | `GET` | Bearer JWT | curriculum nodes under a parent |
| <http://localhost:8000/api/v1/drills> | `GET` / `POST` | Bearer JWT (authoring: teacher/admin) | list published drills / create a drill |
| <http://localhost:8000/api/v1/drills/manage> | `GET` | Bearer JWT (teacher/admin) | all tenant drills, drafts included, with item counts |
| <http://localhost:8000/api/v1/drills/{drill_id}> | `GET` / `PATCH` | Bearer JWT (PATCH: teacher/admin) | published drill detail / update a drill |
| <http://localhost:8000/api/v1/drills/{drill_id}/items> | `POST` | Bearer JWT (teacher/admin) | append an item to a drill |
| <http://localhost:8000/api/v1/drills/{drill_id}/items/{item_id}> | `DELETE` | Bearer JWT (teacher/admin) | remove an item from a tenant drill (`204`) |
| <http://localhost:8000/api/v1/drills/{drill_id}/items/{item_id}/submit> | `POST` | Bearer JWT | grade an answer and auto-capture mistakes |
| <http://localhost:8000/api/v1/analytics/cohort-weakness> | `GET` | Bearer JWT (teacher/admin) | Mistake Vault aggregation by curriculum node |
| <http://localhost:8000/api/v1/mistakes> | `GET` / `POST` | Bearer JWT | list / create Mistake Vault cards |
| <http://localhost:8000/api/v1/mistakes/due?limit=...> | `GET` | Bearer JWT | due review queue |
| <http://localhost:8000/api/v1/mistakes/{card_id}/review> | `POST` | Bearer JWT | apply an SM-2 quality rating |
| <http://localhost:8000/api/v1/mistakes/{card_id}> | `DELETE` | Bearer JWT | delete a Mistake Vault card |
| <http://localhost:8000/api/v1/media/presign-upload> | `POST` | Bearer JWT | S3 pre-signed upload URL |
| <http://localhost:8000/webhooks/bale/{tenant_id}> | `POST` | tenant webhook secret | inbound Bale updates; `/start` onboarding |
| <http://localhost:8000/docs> | `GET` | none | Swagger UI (FastAPI) |
| <http://localhost:8000/redoc> | `GET` | none | ReDoc |
| <http://localhost:8000/openapi.json> | `GET` | none | OpenAPI 3 schema |

Register each tenant's webhook with Bale as
`{PUBLIC_BASE_URL}/webhooks/bale/{tenant_id}` and pass the same value as
`tenants.bale_webhook_secret`. Add new endpoints here (and in the Swagger tags)
as later phases land.

## Background worker (local)

Started with `make worker` (equivalent to
`cd backend && .venv/bin/arq app.workers.arq_worker.WorkerSettings`). It reads
`ARQ_REDIS_URL`, registers `send_daily_due_reminders`, and schedules it daily at
06:00 UTC. No inbound URL is exposed; the worker calls the Bale Bot API and
writes idempotency keys to Redis DB 1.

## Frontend (local)

Started with `cd frontend && npm run dev` (Vite 8). The dev server proxies
`/api` to `http://localhost:8000`; production uses `VITE_API_BASE_URL`.

| Resource | URL | Notes |
| --- | --- | --- |
| Mini App dev server | <http://localhost:5173/> | Bale Mini App frontend |
| Tenant entry point | <http://localhost:5173/?tenant=default> | `tenant` query selects the tenant slug |
| Teacher drills | <http://localhost:5173/teacher/drills> | teacher/admin only; drill authoring |
| Teacher analytics | <http://localhost:5173/teacher/analytics> | teacher/admin only; cohort weakness heatmap |
| Web app manifest | <http://localhost:5173/manifest.webmanifest> | `dir: rtl`, `lang: fa`, `display: standalone` |
| API proxy (dev) | `http://localhost:5173/api/*` → `http://localhost:8000/api/*` | Vite `server.proxy` |

## Third-party services

| Service | URL | Used for |
| --- | --- | --- |
| Bale Bot API | `https://tapi.bale.ai` (`BALE_API_BASE_URL`) | bot messages and webhook registration |
| Bale webhook (per tenant) | `https://<public-host>/webhooks/bale/<tenant_id>` | inbound updates; secret via `X-Bale-Bot-Api-Secret-Token` |
| Bale Mini App (local) | `http://localhost:5173/?tenant=<tenant_slug>` | `MINI_APP_BASE_URL` in production; button target in the `/start` reply |
| npm registry | <https://registry.npmjs.org/> | frontend dependencies (`package-lock.json`) |
| PyPI | <https://pypi.org/> | Python dependencies (`uv.lock`) |
| Docker Hub | <https://hub.docker.com/> | `postgres:16-alpine`, `redis:7-alpine`, `pgsty/silo`, `pgsty/mc` |
| FastAPI docs | <https://fastapi.tiangolo.com/> | framework documentation |
| SQLAlchemy 2.0 docs | <https://docs.sqlalchemy.org/en/20/> | ORM documentation |
| Alembic docs | <https://alembic.sqlalchemy.org/> | migration documentation |

### Placeholder hostnames

No deployment environment exists yet. When one is created, record it here:

| Environment | API base URL | Frontend URL |
| --- | --- | --- |
| Local | `http://localhost:8000` | `http://localhost:5173` |
| Staging | *TBD* | *TBD* |
| Production | *TBD* | *TBD* |
