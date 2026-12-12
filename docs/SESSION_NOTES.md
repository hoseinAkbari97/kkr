# Session Notes

Running log of build sessions: what was done, why, how it was verified, and what
comes next. Newest session first. Append a new entry at the top rather than
rewriting history.

---

## 2026-12-12 — Phase 5 completion: teacher tools, analytics and ARQ reminders

**Scope:** teacher-facing drill management, cohort-weakness analytics, a
role-gated frontend, Bale webhook update deduplication, and the daily ARQ
reminder job. No AI/LLM features and no Telegram integration were added.
Production deployment remains out of scope.

### Delivered

- `GET /api/v1/drills/manage` returns every tenant drill (drafts included) with
  `item_count`, ordered `created_at DESC`; declared before the UUID
  `/drills/{drill_id}` route. `DELETE /api/v1/drills/{drill_id}/items/{item_id}`
  removes items tenant-scoped and returns `204`.
- `GET /api/v1/analytics/cohort-weakness` aggregates `mistake_cards` per
  curriculum node: total and due mistakes, distinct affected students, average
  ease factor (2 dp), error-tag breakdown, sorted by total mistakes descending.
  Mounted in `app/main.py`; teacher/admin only and tenant-isolated.
- `app/workers/arq_worker.py` adds `WorkerSettings` and
  `send_daily_due_reminders`, a daily 06:00 UTC cron that decrypts each tenant
  token, targets students with due cards, sends the Persian count message with a
  `web_app` review button, and uses Redis `SET NX EX 72000` per
  tenant/user/day. `BaleAPIError` is logged and counted as `failed`.
- `app/api/webhooks.py` claims `webhook:bale:{tenant_id}:{update_id}` for 24
  hours when `update_id` is an integer, returning
  `{"ok": true, "duplicate": true}` without reprocessing. `app/core/redis.py`
  reuses `app.state.redis`, or opens a short-lived client when the ASGI
  transport skips lifespan.
- Frontend: typed API helpers (`getManagedDrills`, `createDrill`, `updateDrill`,
  `addDrillItem`, `deleteDrillItem`, `getCohortWeakness`), `RequireTeacher`
  guard, `/teacher/drills` authoring panel, `/teacher/analytics` heatmap and a
  role-gated bottom-navigation tab.
- Tests: `backend/tests/test_phase5_teacher_and_worker.py` (5 tests) and three
  frontend suites (`TeacherRoleGuard`, `TeacherDrills`, `TeacherAnalytics`).

### Decisions and deviations

| Decision | Reason |
| --- | --- |
| Redis dependency falls back to a short-lived client | `httpx.ASGITransport` does not run lifespan, so `app.state.redis` is absent in tests; production still reuses the shared pool. |
| Worker accepts an optional `AsyncSession` and `ctx["redis"]` | The pytest fixtures roll back an outer transaction; a worker-owned session would not see uncommitted rows. ARQ itself calls the task with `ctx` only. |
| Detach `drill_auto` cards instead of cascading on item delete | Preserves review history while allowing authoring edits. |
| Analytics issues two grouped queries | One aggregate plus a tag breakdown avoids N+1 while keeping the SQL portable. |
| Frontend maps 404 from another tenant to the same response as "not found" | Keeps cross-tenant drill/item existence undisclosed. |

### Verification evidence

| Check | Command | Result |
| --- | --- | --- |
| Backend tests | `cd backend && .venv/bin/pytest -q` | 57 passed |
| Phase 5 tests | `cd backend && .venv/bin/pytest tests/test_phase5_teacher_and_worker.py -q` | 5 passed |
| Type check | `cd frontend && npx tsc --noEmit` | 0 errors, exit 0 |
| Unit tests | `cd frontend && npm run test` | 7 files, 15 tests passed |
| Production build | `cd frontend && npm run build` | exit 0 |

### Next steps

1. Production deployment and container images (not started).
2. Add frontend coverage and the ARQ worker to CI once a workflow is agreed.
3. Consider code-splitting the frontend bundle (Vite chunk-size warning).

---

## 2026-12-12 — Phase 4 completion: build fix and Vitest suite

**Scope:** repair the React/TypeScript Mini App scaffold, make the production
bundle build cleanly, add the PWA manifest, and implement the required Vitest
suite. No Phase 5 features (background ARQ jobs, deployment) were started.

### Delivered

- Fixed all TypeScript diagnostics (`tsc -b` initially reported 22): missing
  React hook imports, the `useAuthContext` export, typed API responses,
  `window.Bale` global typing, unused imports, and the optional `drillId` route
  prop.
- Rebuilt the frontend data layer around the actual backend contracts:
  `authBaleMiniApp` sends snake_case `tenant_slug` / `init_data` and returns
  `{access_token, token_type, user}`; `getMe` returns
  `{user, tenant_slug}`; due mistakes return `{items, total}`.
- Auth now exchanges Bale `initData` for a JWT, stores the **JWT** (not a user
  id) in `sessionStorage`, validates stored tokens via `/auth/me`, and renders a
  dev fallback login screen when Bale is absent and no token exists.
- `MathText` escapes prose, renders inline `$...$` and display `$$...$$` KaTeX
  inside `dir="ltr"` wrappers, and keeps surrounding Persian prose RTL.
- `DrillSolver` loads a drill, renders MCQ / True-False / fill-blank items,
  submits answers, displays the server `solution.explanation`, and shows the
  Mistake Vault badge when `mistake_card_id` is returned.
- `ReviewQueue` reveals SM-2 rating buttons, calls `reviewMistake(cardId,
  rating)`, advances through due cards and shows an empty state after the last
  card.
- Added `public/manifest.webmanifest` (`dir: "rtl"`, `lang: "fa"`,
  `display: "standalone"`) and linked it from `index.html`.
- Tailwind v4 PostCSS setup (`@tailwindcss/postcss`, `@import "tailwindcss"`)
  and the missing `katex` runtime dependency.
- Vitest configured with `jsdom` + `@testing-library/jest-dom`; `npm run test`
  now runs the suite. Root `tsconfig.json` extends the app config so
  `npx tsc --noEmit` performs a real check instead of skipping project
  references.

### Decisions and deviations

| Decision | Reason |
| --- | --- |
| Align frontend types with the FastAPI schemas rather than changing the backend | The backend already had tests for these response shapes; the scaffold had guessed wrong. |
| `AuthProvider` renders the dev login screen when unauthenticated | Matches the required fallback behaviour and keeps feature components simple. |
| Keep `useAuth` as an alias of `useAuthContext` | Preserves the older scaffold import while components use the clearer name. |
| Use `vitest.config.ts` separate from `vite.config.ts` | Keeps test-only settings out of the production Vite config. |
| Upgrade PostCSS to the Tailwind v4 plugin | `tailwindcss` is no longer a PostCSS plugin in v4; the previous config produced no usable styles. |

### Verification evidence

| Check | Command | Result |
| --- | --- | --- |
| Type check | `cd frontend && npx tsc --noEmit` | 0 errors, exit 0 |
| Production build | `cd frontend && npm run build` | `tsc -b` clean, Vite bundle built, exit 0 |
| Unit tests | `cd frontend && npm run test` | 4 files, 8 tests passed |
| Manifest | `public/manifest.webmanifest` + `index.html` link | present with `rtl` / `fa` / `standalone` |

### Next steps

1. Phase 5: background ARQ jobs and production deployment (not started).
2. Consider code-splitting the ~533 kB frontend bundle (Vite chunk-size warning).
3. Add frontend coverage to CI once a workflow is agreed.

---


**Scope:** encrypted bot-token handling, Bale Bot API client, multi-tenant
webhook ingestion, Mini App `initData` HMAC-SHA256 authentication, JWT
dependencies, migration and tests. Still out of scope: Drill and Mistake Vault
business logic, SRS review flow, frontend UI.

### Delivered

- Dependencies: `cryptography` (51.0.1) and `PyJWT` (2.15.1); backend version
  bumped to 0.2.0.
- Settings: `TOKEN_ENCRYPTION_KEY` (renamed from `BALE_TOKEN_ENCRYPTION_KEY`,
  which is still accepted as a fallback), `JWT_SECRET_KEY`, `JWT_ALGORITHM`,
  `JWT_EXPIRE_MINUTES`, `MINI_APP_BASE_URL`, `INIT_DATA_MAX_AGE_SECONDS`.
- `tenants.bale_webhook_secret` (`varchar(128)`, nullable) and migration
  `7dfd4f2b9fc6_add_tenant_webhook_secret.py`.
- `app/core/security.py`: Fernet encrypt/decrypt, JWT issue/decode, and a
  strict `initData` verifier (size and field caps, duplicate-key rejection,
  `compare_digest`, 30 s future skew, configurable max age).
- `app/services/bale_client.py`: async `BaleClient` (`get_me`, `set_webhook`,
  `delete_webhook`, `send_message`) with `BaleAPIError`.
- `app/api/deps.py`: `get_current_user` (re-reads the user and checks tenant
  activity) and `require_role` factory.
- Endpoints: `POST /api/v1/auth/bale-miniapp`, `GET /api/v1/auth/me`,
  `POST /webhooks/bale/{tenant_id}`; routers mounted in `app/main.py`.
- `scripts/configure_tenant_bot.py` to set a tenant's encrypted token, bot
  username and webhook secret.
- `tests/test_phase2_auth_and_bale.py` (19 tests).

### Decisions and deviations

| Decision | Reason |
| --- | --- |
| Kept `BALE_TOKEN_ENCRYPTION_KEY` as an accepted alias | Existing local `.env` and earlier docs used that name; the new canonical name is `TOKEN_ENCRYPTION_KEY` per spec. |
| JWT payload uses `sub` / `tenant_id` / `role`, `exp` and `iat` required | PyJWT can enforce required claims at decode time instead of hand-checking. |
| `get_current_user` re-queries the user joined with the tenant | A valid signature is not enough: deleted users and deactivated tenants must lose access immediately. |
| Webhook looks up tenants with `db.get`, secret check uses `compare_digest` | Constant-time comparison for the shared secret; no secret means unsigned updates are accepted for local dev only. |
| Bot-token decryption failures on webhooks are logged, not raised | Bale would otherwise retry an update the tenant can never process. |
| `/start` reuses the same upsert helper as Mini App login | One invariant — one user per `(tenant_id, bale_user_id)` — instead of two implementations. |
| Tests override `get_db` with the savepoint session | Keeps endpoint tests isolated and rollback-safe, matching Phase 1's fixture. |

### Verification evidence

| Check | Command | Result |
| --- | --- | --- |
| Migration applies | `alembic upgrade head` | `dfd7313897b1 -> 7dfd4f2b9fc6` |
| No schema drift | `alembic check` | "No new upgrade operations detected." |
| Full suite | `pytest` | 30 passed (11 Phase 1 + 19 Phase 2) |
| Script end-to-end | `configure_tenant_bot.py` on the `default` tenant | token encrypted, decrypts to the input, then reverted |
| Live server | `uvicorn` on :8010 + `/openapi.json` | version 0.2.0, all four routes present, `/health` 200 |
| Webhook unknown tenant | `POST /webhooks/bale/<random uuid>` | 404 |

### Known limitations

- Webhook updates are not deduplicated by `update_id`; Bale retries are
  idempotent only through the user upsert.
- No rate limiting on login or webhook endpoints.
- No background worker yet: `BaleClient` calls happen inline in the request.
- `require_role` is implemented and ready but no route uses it until Phase 3.

### Next steps

1. Add webhook update deduplication (short-lived Redis keys on `update_id`).
2. Build the SRS/drill API on top of `get_current_user` and `require_role`.
3. Add a `setWebhook` management endpoint/CLI so operators do not call Bale by
   hand.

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
