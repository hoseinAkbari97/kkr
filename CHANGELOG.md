# Changelog

All notable changes to this project are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
the project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Project documentation: `README.md`, `docs/ARCHITECTURE.md`,
  `docs/URL_CATALOGUE.md`, `docs/SESSION_NOTES.md`, `CONTRIBUTING.md`,
  `CHANGELOG.md`.
- `Makefile` with shortcuts for infrastructure, migrations, seed, tests and the
  dev server.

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

[Unreleased]: https://github.com/hoseinAkbari97/kkr/compare/v0.1.0...main
[0.1.0]: https://github.com/hoseinAkbari97/kkr/releases/tag/v0.1.0
