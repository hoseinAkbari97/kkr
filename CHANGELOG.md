# Changelog

All notable changes to this project are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
the project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Phase 5 backend: `GET /api/v1/drills/manage` (drafts + item counts),
  tenant-scoped `DELETE /api/v1/drills/{drill_id}/items/{item_id}`, and
  `GET /api/v1/analytics/cohort-weakness` with per-node totals, due counts,
  affected students, average ease factor and an error-tag breakdown.
- ARQ worker (`app/workers/arq_worker.py`) with a daily 06:00 UTC cron that
  sends Bale due-review reminders to students, using Redis `SET NX EX`
  idempotency and per-user failure isolation.
- Bale webhook `update_id` deduplication with a 24-hour Redis key, returning
  `{"ok": true, "duplicate": true}` for redelivered updates.
- Teacher/admin frontend: `/teacher/drills` authoring panel (create, publish
  toggle, MCQ/true-false/fill-blank/diagram items, KaTeX preview, diagram
  upload), `/teacher/analytics` RTL heatmap, role guard, and a role-gated bottom
  navigation tab.
- Typed frontend API helpers for managed drills, drill CRUD, drill items and
  cohort weakness.
- Phase 5 tests: webhook dedup, drill management/tenant isolation, analytics
  aggregation/role enforcement, reminder send/skip, plus frontend tests for the
  teacher guard, authoring flow and heatmap.
- Phase 4 frontend: React 19 + Vite + TypeScript Bale Mini App with
  authentication, drill solving, SM-2 review queue, Mistake Vault, RTL/KaTeX
  math rendering and a standalone web app manifest.
- Vitest + Testing Library suite (`jsdom`) covering `MathText`, `AuthContext`,
  `DrillSolver` and `ReviewQueue`; `npm run test` runs the suite.
- `katex` runtime dependency and Tailwind v4 PostCSS setup
  (`@tailwindcss/postcss`).

### Fixed

- Frontend TypeScript build: typed API responses aligned with the FastAPI
  schemas, `useAuthContext` export, missing React hook imports, `window.Bale`
  typing, and the optional `drillId` route prop.
- Auth now stores the JWT returned by Bale login (not a user id) and validates
  stored tokens via `GET /api/v1/auth/me`; a dev fallback login screen is shown
  outside Bale when no token exists.

## [0.2.0] - 2026-12-09

Phase 2: multi-tenant Bale gateway and Mini App authentication. Drill and
Mistake Vault business logic and the frontend remain out of scope.

### Added

- Fernet encryption for per-tenant Bale bot tokens (`TOKEN_ENCRYPTION_KEY`),
  with `encrypt_bot_token` / `decrypt_bot_token` helpers.
- JWT access tokens (`PyJWT`, HS256) issued after Mini App login, plus
  `get_current_user` and `require_role` FastAPI dependencies.
- Bale Mini App `initData` verification: HMAC-SHA256 signature over sorted
  fields, duplicate-key and oversize rejection, constant-time comparison,
  `auth_date` freshness with 30 s clock skew.
- Async `BaleClient` for `getMe`, `setWebhook`, `deleteWebhook` and
  `sendMessage`.
- `POST /api/v1/auth/bale-miniapp` (user upsert on `(tenant_id, bale_user_id)`),
  `GET /api/v1/auth/me`, and `POST /webhooks/bale/{tenant_id}` with `/start`
  onboarding that replies with a Mini App inline button.
- `tenants.bale_webhook_secret` column and migration
  `7dfd4f2b9fc6_add_tenant_webhook_secret.py`.
- `scripts/configure_tenant_bot.py` CLI.
- 19 Phase 2 tests covering encryption, `initData`, login/`me` and webhooks
  (30 tests total).
- Project documentation (`README.md`, `docs/ARCHITECTURE.md`,
  `docs/URL_CATALOGUE.md`, `docs/SESSION_NOTES.md`, `CONTRIBUTING.md`) and a
  `Makefile` with shortcuts for infrastructure, migrations, seed, tests and the
  dev server.

### Changed

- `BALE_TOKEN_ENCRYPTION_KEY` renamed to `TOKEN_ENCRYPTION_KEY`; the old name is
  still read for backwards compatibility.
- Webhook secrets are now stored per tenant instead of in a global setting.

## [0.1.0] - 2026-12-09

Phase 1: infrastructure and data layer. No API business logic, Bale webhooks or
frontend yet.

### Added

- Monorepo scaffold: `docker-compose.yml`, `.env.example`, `backend/`,
  `frontend/` placeholder.
- Docker Compose stack with PostgreSQL 16, Redis 7 and S3-compatible object
  storage, including healthchecks and a bucket bootstrap job for
  `konkoor-media`.
- FastAPI application with a `/health` endpoint that verifies PostgreSQL and
  Redis and returns `200`/`503` accordingly.
- `pydantic-settings` configuration shared by the app, Alembic and tests.
- Async SQLAlchemy 2.0 layer: engine, session factory, `get_db` dependency and a
  deterministic constraint naming convention.
- Database schema with UUID primary keys, UTC timestamps and native enums:
  `tenants`, `users`, `curriculum_nodes`, `drills`, `drill_items`,
  `mistake_cards`, `review_logs`.
- Multi-tenancy constraints, including the partial unique index on
  `(tenant_id, bale_user_id)` where `bale_user_id IS NOT NULL`.
- SM-2 spaced-repetition state on `mistake_cards` (`ease_factor`,
  `interval_days`, `repetitions`, `next_review_at`) with sanity checks.
- Initial Alembic migration, with hand-written enum drops in `downgrade()`.
- Idempotent seed script: default B2C tenant plus the Experimental Sciences →
  Grade 12 → Biology → Chapter 1 curriculum subtree with two subtopics.
- pytest suite (11 tests) covering tables, tenancy rules, cascades, SM-2
  defaults, quality-rating bounds, enum storage and the health endpoint.

[Unreleased]: https://github.com/hoseinAkbari97/kkr/compare/v0.2.0...main
[0.2.0]: https://github.com/hoseinAkbari97/kkr/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/hoseinAkbari97/kkr/releases/tag/v0.1.0
