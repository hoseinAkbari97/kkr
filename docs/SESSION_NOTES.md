# Session Notes

Running log of build sessions: what was done, why, how it was verified, and what
comes next. Newest session first. Append a new entry at the top rather than
rewriting history.

---

## 2026-12-09 — Phase 1: scaffold, infrastructure, schema

**Scope (as specified):** monorepo scaffold, docker-compose infrastructure,
SQLAlchemy 2.0 async models, Alembic migrations, idempotent seed, verification
tests. Explicitly **out of scope:** API business logic, Bale webhooks, frontend.

### Delivered

- Monorepo layout: `docker-compose.yml`, `.env.example`, `backend/`, `frontend/.gitkeep`.
- Compose stack: PostgreSQL 16, Redis 7 (AOF on), S3-compatible storage, plus a
  one-shot bucket bootstrap job that creates `konkoor-media`.
- Backend package with FastAPI app, `pydantic-settings` config, async engine and
  session factory, deterministic constraint naming convention.
- All seven tables: `tenants`, `users`, `curriculum_nodes`, `drills`,
  `drill_items`, `mistake_cards`, `review_logs`, with the requested UUID keys,
  UTC timestamps, enums, FKs, indexes and check constraints.
- Initial Alembic migration `dfd7313897b1_initial_schema.py`.
- Idempotent seed: default B2C tenant + Experimental Sciences → Grade 12 →
  Biology → Chapter 1 → two subtopics.
- 11 tests covering schema, tenancy rules, cascades, SM-2 defaults and `/health`.
- Documentation set: `README.md`, `docs/ARCHITECTURE.md`,
  `docs/URL_CATALOGUE.md`, `docs/SESSION_NOTES.md`, `CONTRIBUTING.md`,
  `CHANGELOG.md`, `Makefile`.

### Decisions and deviations

| Decision | Reason |
| --- | --- |
| S3 storage runs `pgsty/silo` instead of `minio/minio` | Upstream MinIO community images were withdrawn in September 2026. Silo is a maintained drop-in fork with the same S3 API, environment variables and on-disk format, so app code and `boto3` usage remain MinIO-compatible. Documented in `docker-compose.yml`. |
| Host ports 5432 / 6379 / 9000 / 9001 | Verified free before starting. Other local containers use 5433 / 3307. |
| SQLAlchemy pinned `>=2.0.36,<2.1` | Requirement is "SQLAlchemy 2.0"; installed 2.0.59. Prevents an accidental 2.1 upgrade. |
| `next_review_at` nullable + indexed | `NULL` encodes "never reviewed / not scheduled", so the due queue treats those cards as due immediately instead of inventing a timestamp. |
| Enums store lowercase values | A single `values_callable` in `pg_enum()` keeps PostgreSQL values equal to the Python enum values, avoiding `STUDENT` vs `student` drift in raw SQL. |
| `pythonpath = ["."]` in pytest config | Running `pytest` otherwise failed with `ModuleNotFoundError: No module named 'app'`. |
| Hand-added `DROP TYPE` in migration downgrade | Alembic autogenerate does not emit enum type drops, so `downgrade base` would fail on re-upgrade. |
| `server_default=now()` on `review_logs.reviewed_at` | Autogenerate initially used a Python-side default only; the column should be correct for inserts from raw SQL too. |
| No README/docs existed; added now | Requested in the follow-up session. |

### Verification evidence

| Check | Command | Result |
| --- | --- | --- |
| Stack comes up clean | `docker compose up -d` | `postgres`, `redis`, `minio` all healthy; `minio-init` exited 0 |
| Bucket created and usable | `boto3` put + get round-trip | returned `phase1-ok` |
| Migration generates | `alembic revision --autogenerate -m "initial_schema"` | produced `dfd7313897b1` |
| Migration applies | `alembic upgrade head` | success |
| Models match DB | `alembic check` | "No new upgrade operations detected." |
| Reversible | `alembic downgrade base` → `alembic upgrade head` | success both ways |
| Seed is idempotent | `python scripts/seed.py` ×3 | 1 tenant, 6 curriculum nodes; later runs report "already exists" |
| Tests | `pytest` | 11 passed |
| Health | `uvicorn` + `curl /health` | `200` with `{"status":"ok","checks":{"database":"ok","redis":"ok"}}` |

Version notes: PostgreSQL 16.16, SQLAlchemy 2.0.59, Python 3.14.6, Docker 29.1.3.

### Working state at end of session

- Compose stack running and healthy; schema at `head`; seed applied.
- Git repository initialized; commit `fc8314f` ("initial") on `main`, tracking
  `origin/main` (`https://github.com/hoseinAkbari97/kkr.git`). Working tree clean.
- `.env` exists locally (copy of `.env.example`) and is git-ignored.

### Known limitations

- No authentication, no business endpoints, no background worker process yet —
  `ARQ_REDIS_URL` is configured but nothing consumes it.
- No CI pipeline; checks are run manually.
- No deployment configuration (Dockerfiles for the backend, staging/production
  hosts).
- No license file: distribution terms are undecided.

### Next steps

1. Phase 2: API skeleton with tenant resolution, auth boundaries, and Bale
   webhook endpoint; add per-router docs to `URL_CATALOGUE.md`.
2. Add a backend `Dockerfile` and a compose `api` service so the stack runs
   without a host virtualenv.
3. Add CI (lint + `pytest` against service containers) once a remote workflow is
   agreed.
4. Decide the project license.

---

## Session entry template

```markdown
## YYYY-MM-DD — <short title>

**Scope:** ...

### Delivered
- ...

### Decisions and deviations
| Decision | Reason |
| --- | --- |

### Verification evidence
| Check | Command | Result |
| --- | --- | --- |

### Open items / next steps
1. ...
```
