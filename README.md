# Konkoor Platform

Multi-tenant educational platform for Konkoor (Iranian university entrance exam)
preparation: curriculum-aligned drills, a "Mistake Vault" of wrong answers, and
spaced-repetition review, delivered primarily through the Bale messenger.

> **Status: Phase 1 complete.** This repository currently contains the monorepo
> scaffold, local infrastructure, the full database schema, seed data and
> verification tests. There is no business API, no Bale webhook handler and no
> frontend UI yet — `/health` is the only endpoint.

---

## Stack

| Layer | Technology |
| --- | --- |
| API | FastAPI + Uvicorn (ASGI) |
| Database | PostgreSQL 16 (`asyncpg`, SQLAlchemy 2.0 async ORM) |
| Migrations | Alembic |
| Cache / queue broker | Redis 7 (`arq` worker URL reserved) |
| Object storage | S3-compatible (MinIO/Silo) via `boto3` |
| Config | `pydantic-settings` (`.env`) |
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
│   │   ├── main.py             # FastAPI app + /health
│   │   ├── core/
│   │   │   ├── config.py       # pydantic-settings Settings
│   │   │   └── database.py     # engine, session factory, Base, get_db
│   │   └── models/             # SQLAlchemy 2.0 models (7 tables)
│   ├── alembic/                # Async migration environment
│   ├── scripts/seed.py         # Idempotent tenant + curriculum seed
│   ├── tests/                  # Schema + health integration tests
│   ├── pyproject.toml
│   └── uv.lock
├── frontend/                   # Placeholder for the Phase 4 frontend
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

# 6. Run
uvicorn app.main:app --reload --port 8000
```

Then check readiness:

```bash
curl -fsS http://localhost:8000/health
# {"status":"ok","service":"Konkoor","environment":"development",
#  "checks":{"database":"ok","redis":"ok"}}
```

Interactive API docs: <http://localhost:8000/docs> (Phase 1 exposes only `/health`).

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
| Run tests | `make test` |
| Run dev server | `make dev` |
| Health check | `make health` |

## Configuration

Every setting lives in `.env` (git-ignored); `.env.example` is the template and
is the source of truth for names. Settings are loaded by
`backend/app/core/config.py` from the repository root `.env` (then
`backend/.env` as a fallback).

| Variable | Purpose | Local default |
| --- | --- | --- |
| `DATABASE_URL` | asyncpg URL for app, Alembic and tests | `postgresql+asyncpg://konkoor:konkoor@localhost:5432/konkoor` |
| `REDIS_URL` | cache / general Redis DB | `redis://localhost:6379/0` |
| `ARQ_REDIS_URL` | background worker queue DB (Phase 2+) | `redis://localhost:6379/1` |
| `S3_ENDPOINT_URL` | S3 API used by the backend | `http://localhost:9000` |
| `S3_PUBLIC_ENDPOINT_URL` | base URL used for browser-facing media links | `http://localhost:9000` |
| `S3_BUCKET` | media bucket, created by `minio-init` | `konkoor-media` |
| `BALE_TOKEN_ENCRYPTION_KEY` | Fernet key to encrypt per-tenant bot tokens at rest | *(empty)* |
| `BALE_WEBHOOK_SECRET` | verification secret for Bale webhooks (Phase 2) | *(empty)* |

**Never commit `.env`.** Generate a production `BALE_TOKEN_ENCRYPTION_KEY` with:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

## Data model

Seven tables, all with UUID primary keys and UTC timestamps. Multi-tenancy is
enforced by a `tenant_id` foreign key on every tenant-owned row.

| Table | Purpose |
| --- | --- |
| `tenants` | Workspace/organization. The seeded `default` tenant is the B2C entry point (`is_default_b2c = true`). |
| `users` | Students, teachers and admins. A Bale account is unique **per tenant** only when `bale_user_id` is set. |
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
```

Coverage: table/enum existence, tenant isolation of Bale IDs, curriculum tree and
cascades, drill item cascade, SM-2 defaults, review cascade, quality-rating range,
lowercase enum storage, and `/health` returning 200 with both datastores.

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

## Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — layering, tenancy, schema, conventions
- [`docs/URL_CATALOGUE.md`](docs/URL_CATALOGUE.md) — every repository, service and endpoint URL
- [`docs/SESSION_NOTES.md`](docs/SESSION_NOTES.md) — build log, verification evidence, next steps
- [`CONTRIBUTING.md`](CONTRIBUTING.md) — workflow and code conventions
- [`CHANGELOG.md`](CHANGELOG.md) — release history

## Roadmap

- **Phase 1 — done:** monorepo, infrastructure, schema, migrations, seed, health checks.
- **Phase 2+ — not yet specified:** business API and Bale webhooks/bot flows.
- **Phase 4 — not yet started:** web frontend in `frontend/`.
