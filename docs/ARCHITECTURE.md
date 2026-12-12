# Architecture

Phases 1–5 establish the foundations, the Bale gateway, the student-facing Mini
App and teacher tooling: configuration, an async database layer, the complete
schema, reference data, health reporting, encrypted per-tenant bot credentials,
webhook ingestion with update deduplication, Mini App authentication, the
learning engines, the React/Vite frontend, cohort-weakness analytics and a
scheduled ARQ reminder worker. Production deployment remains out of scope.

## Layering

```text
app/main.py             ASGI app, lifespan (Redis client), routers, /health
app/api/deps.py         bearer authentication, role guards
app/api/auth.py         Mini App login, /me
app/api/curriculum.py   curriculum node/tree reads
app/api/drills.py       drill authoring, submission, auto-capture, teacher management
app/api/media.py        S3 pre-signed uploads
app/api/mistakes.py     Mistake Vault, due queue, reviews
app/api/analytics.py    teacher/admin cohort-weakness aggregation
app/api/webhooks.py     per-tenant Bale webhook with update deduplication
app/core/config.py      pydantic-settings Settings (single source of config)
app/core/database.py    async engine, AsyncSessionLocal, get_db dependency, Base
app/core/redis.py       shared-or-short-lived Redis dependency
app/core/security.py    Fernet, JWT helpers, initData verification
app/workers/arq_worker.py  ARQ WorkerSettings + daily reminder cron
app/models/*            SQLAlchemy 2.0 declarative models (typed Mapped[...])
app/services/srs.py     pure SM-2 scheduler
app/services/storage.py S3 pre-signed URLs
app/services/*          outbound clients (Bale Bot API)
alembic/                async migration environment
scripts/seed.py         idempotent reference data
scripts/configure_tenant_bot.py  bot credentials CLI
tests/                  integration tests against the docker compose stack

frontend/src/
  main.tsx              router, AuthProvider, RTL layout
  lib/api.ts            typed backend client (JWT in sessionStorage)
  lib/bale.ts           safe Bale WebApp SDK wrapper
  context/AuthContext   initData -> JWT, stored-token validation, dev fallback
  components/MathText   inline/display KaTeX inside LTR containers
  features/*            drills, review queue, Mistake Vault, home
  features/teacher/*    role guard, drill authoring, cohort weakness
  __tests__/            Vitest + Testing Library suites
```

Rules of thumb:

- Routers/handlers never construct SQLAlchemy engines; they depend on `get_db`.
- Anything outside `app/core/database.py` imports `Base` from `app.models.base`,
  which re-exports it, so the metadata and naming convention stay single-sourced.
- Every new model must be imported in `app/models/__init__.py`, otherwise
  Alembic autogenerate will not see it.
- Settings are only read through `app.core.config.settings`; no `os.environ`
  access in application code.

## Conventions

| Concern | Convention |
| --- | --- |
| Primary keys | `uuid` (`gen_random_uuid()` server default, `uuid4` client default) |
| Timestamps | `timestamptz`, always UTC; `utcnow()` helper is timezone-aware |
| Enums | Native PG enums via `pg_enum()`; members store their lowercase `value` |
| Constraint names | Deterministic, from `NAMING_CONVENTION` in `database.py` |
| Cascade | Declared on FKs (`ondelete`) and mirrored in ORM relationships |
| Tenancy | `tenant_id` FK on every tenant-owned table; queries must filter by it |
| Auth | JWT carries `sub`, `tenant_id`, `role`; rows are re-read on every request |
| Secrets | Bot tokens encrypted with Fernet at rest; never logged or returned |
| Async | `asyncpg` + `AsyncSession`; no sync sessions anywhere |

Because enums are stored as lowercase values, always compare against
`Enum.MEMBER` in Python and `'member_value'` in raw SQL.

## Entity relationships

```text
tenants 1─┬─* users ──┬─* drills (as author)
          │           ├─* mistake_cards (as student)
          │           └─* review_logs (as student)
          ├─* drills
          ├─* mistake_cards
          └─* review_logs

curriculum_nodes (self-referencing tree)
  major → grade → subject → chapter → subtopic
  1─* drills
  1─* mistake_cards

drills 1─* drill_items ──0..1─* mistake_cards (source_drill_item_id)
mistake_cards 1─* review_logs
```

`curriculum_nodes` is **global** (not tenant-scoped): the syllabus is shared by
every tenant. Only content that a tenant owns — users, drills, cards, logs —
carries `tenant_id`.

## Schema reference

### `tenants`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `slug` | `varchar(64)` | unique, indexed — stable identifier used in URLs/config |
| `name` | `varchar(255)` | display name |
| `is_default_b2c` | `bool` | default `false`; exactly the B2C entry tenant sets `true` |
| `bale_bot_token_encrypted` | `varchar(1024)` NULL | Fernet ciphertext, keyed by `TOKEN_ENCRYPTION_KEY` |
| `bale_bot_username` | `varchar(64)` NULL | bot handle for deep links |
| `bale_webhook_secret` | `varchar(128)` NULL | expected `X-Bale-Bot-Api-Secret-Token`; NULL accepts unsigned updates (dev only) |
| `is_active` | `bool` | default `true`; soft-disable a tenant |
| `created_at` | `timestamptz` | |

### `users`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `tenant_id` | `uuid` FK → `tenants.id` | indexed, NOT NULL |
| `bale_user_id` | `bigint` NULL | indexed; set once the user links a Bale account |
| `phone_number` | `varchar(20)` NULL | |
| `full_name` | `varchar(255)` | |
| `role` | `user_role` | `student` (default) / `teacher` / `admin` |
| `created_at` | `timestamptz` | |

Indexes: `uq_users_tenant_bale_user_id` unique on `(tenant_id, bale_user_id)`
**where `bale_user_id IS NOT NULL`**. This is what allows unlimited not-yet-linked
users while preventing two students from sharing a Bale account inside a tenant.
The same `bale_user_id` may exist in a different tenant.

### `curriculum_nodes`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `parent_id` | `uuid` FK → self, `ON DELETE CASCADE` | NULL for roots (majors) |
| `node_type` | `curriculum_node_type` | `major`, `grade`, `subject`, `chapter`, `subtopic` |
| `title_fa` | `varchar(255)` | Persian title |
| `order_index` | `int` | display ordering among siblings, default `0` |

No timestamps: the syllabus is reference data. Children cascade with the parent
both in the database and in the ORM (`all, delete-orphan`).

### `drills`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `tenant_id` | `uuid` FK → `tenants.id` | indexed |
| `author_id` | `uuid` FK → `users.id` | teacher who created it |
| `curriculum_node_id` | `uuid` FK → `curriculum_nodes.id` | indexed |
| `title` | `varchar(255)` | |
| `is_published` | `bool` | default `false`; drafts are invisible to students |
| `created_at` | `timestamptz` | |

### `drill_items`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `drill_id` | `uuid` FK → `drills.id`, `ON DELETE CASCADE` | indexed |
| `item_type` | `drill_item_type` | `mcq`, `true_false_trap`, `fill_blank`, `diagram_label` |
| `prompt_json` | `jsonb` | question payload: text, LaTeX, options, image keys |
| `solution_json` | `jsonb` | answer/explanation payload |
| `order_index` | `int` | default `0`; ORM orders items by it |

Both JSONB columns are mutable-tracked (`MutableDict`), so in-place edits are
persisted without reassigning the attribute.

### `mistake_cards`

The Mistake Vault. Each row is one wrong answer a student wants to master.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `tenant_id` | `uuid` FK → `tenants.id` | indexed |
| `student_id` | `uuid` FK → `users.id` | indexed |
| `curriculum_node_id` | `uuid` FK → `curriculum_nodes.id` NULL | indexed; lets the vault be grouped by topic |
| `source_type` | `mistake_source_type` | `drill_auto` (from a drill) or `manual_photo` (uploaded) |
| `source_drill_item_id` | `uuid` FK → `drill_items.id` NULL | set for `drill_auto` |
| `error_tag` | `error_tag` | `conceptual_gap`, `formula_slip`, `trap_wording`, `time_pressure`, `careless` |
| `image_s3_key` | `varchar(512)` NULL | object key in `S3_BUCKET`, never a full URL |
| `question_text` | `text` NULL | filled by the OCR pipeline for photo cards |
| `user_notes` | `text` NULL | student's own note |
| `ease_factor` | `float` | SM-2, default `2.5`, `CHECK >= 1.3` |
| `interval_days` | `int` | SM-2, default `0`, `CHECK >= 0` |
| `repetitions` | `int` | SM-2, default `0`, `CHECK >= 0` |
| `next_review_at` | `timestamptz` NULL | indexed; NULL = never scheduled, due immediately |
| `created_at` | `timestamptz` | |

SM-2 state lives on the card so the due queue is a single indexed scan
(`next_review_at <= now()`), with `review_logs` kept as the append-only history
needed to recompute or migrate the algorithm later.

### `review_logs`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `tenant_id` | `uuid` FK → `tenants.id` | indexed |
| `student_id` | `uuid` FK → `users.id` | indexed |
| `mistake_card_id` | `uuid` FK → `mistake_cards.id`, `ON DELETE CASCADE` | indexed |
| `quality_rating` | `smallint` | `CHECK 0..5` |
| `reviewed_at` | `timestamptz` | default `now()`, indexed |

Rows are append-only: correct a review by inserting another one, never by
updating history.

## Request lifecycle

1. Uvicorn starts the app; the lifespan opens a shared async Redis client on
   `app.state.redis` and disposes the engine on shutdown.
2. Each request that needs the database gets a fresh `AsyncSession` from
   `get_db`, which rolls back on exception.
3. `/health` issues `SELECT 1` and `PING`. The endpoint owns its session so it
   reports the truth even when the DB dependency itself would fail; it returns
   `200` when both checks pass and `503` with per-check errors otherwise.

## Authentication and Bale integration

Two independent flows share the same per-tenant bot token.

**Mini App login** (`POST /api/v1/auth/bale-miniapp`)

1. Resolve the active tenant by slug; reject if it has no encrypted bot token.
2. Decrypt the token and verify `initData`:
   - input capped at 16 KiB and 64 fields, strict query-string parsing, duplicate
     keys rejected;
   - `data_check_string` = all fields except `hash`, sorted by key, `key=value`
     joined with `\n`, using decoded values exactly as received;
   - key = `HMAC-SHA256(b"WebAppData", bot_token)`, signature =
     `HMAC-SHA256(key, data_check_string)`, compared with `compare_digest`;
   - `auth_date` must be within `INIT_DATA_MAX_AGE_SECONDS` with 30 s allowed
     clock skew into the future.
3. Upsert `users` on `(tenant_id, bale_user_id)`, refresh `full_name` from the
   Bale profile, and issue an HS256 JWT (`sub`, `tenant_id`, `role`, `iat`,
   `exp`).

`GET /api/v1/auth/me` uses `get_current_user`: it decodes the JWT, re-reads the
user with `(id, tenant_id)`, and checks `tenants.is_active`. Deactivating a
tenant or deleting a user invalidates existing tokens immediately. `require_role`
builds on that dependency and returns 403 for roles outside its allow-list.

**Webhook ingestion** (`POST /webhooks/bale/{tenant_id}`)

1. Resolve the active tenant; 404 otherwise.
2. If `bale_webhook_secret` is set, compare it with
   `X-Bale-Bot-Api-Secret-Token` (or `?secret=`) using `compare_digest`; 403 on
   mismatch.
3. Parse the update. If it carries an integer `update_id`, atomically claim
   `webhook:bale:{tenant_id}:{update_id}` with Redis `SET NX EX 86400`. An
   already-claimed id returns `{"ok": true, "duplicate": true}` immediately.
4. `/start` upserts the sender and replies through `BaleClient.send_message`
   with an inline `web_app` button pointing at
   `MINI_APP_BASE_URL/?tenant=<slug>`.
5. Return `{"ok": true}` for every handled or ignored update so Bale stops
   retrying. Delivery failures are logged but still acknowledged.

The `BaleClient` posts to `{BALE_API_BASE_URL}/bot{token}/{method}` and raises
`BaleAPIError` for non-2xx or `ok: false` responses. Tokens live only in the
URL built at call time, never in logs.

## Learning engines

### SM-2 scheduling (`app/services/srs.py`)

`calculate_sm2(ease_factor, interval_days, repetitions, quality, now)` is pure
and side-effect free, which makes it deterministic and trivially testable:

| Input | Result |
| --- | --- |
| `quality < 3` (lapse) | `repetitions = 0`, `interval_days = 1` |
| `quality >= 3`, `repetitions = 0` | `interval_days = 1`, `repetitions += 1` |
| `quality >= 3`, `repetitions = 1` | `interval_days = 6`, `repetitions += 1` |
| `quality >= 3`, `repetitions >= 2` | `interval_days = round(interval_days * ease_factor)`, `repetitions += 1` |

Ease is always updated with `max(1.3, ef + (0.1 - (5-q) * (0.08 + (5-q) * 0.02)))`
and `next_review_at = now + interval_days`. Quality outside `0..5` raises
`ValueError`. The review endpoint applies the result and appends a
`review_logs` row in the same transaction, so state and history cannot diverge.

### Mistake Vault (`app/api/mistakes.py`)

- Every query filters on `tenant_id == current_user.tenant_id` **and**
  `student_id == current_user.id`; other users' cards return 404, not 403, so
  their existence is not disclosed.
- Manual cards are `manual_photo`, `next_review_at = NULL` (due immediately).
- `GET /due` selects `next_review_at IS NULL OR next_review_at <= now`, ordered
  `NULLS FIRST` then by timestamp, so never-reviewed cards come first.
- `image_s3_key` must start with
  `tenants/{tenant_id}/users/{user_id}/`; list responses add a short-lived
  pre-signed `image_url`.

### Drills and grading (`app/api/drills.py`)

- Authoring (`POST`, `PATCH`, `POST /items`) requires `teacher` or `admin` and
  is scoped to the caller's tenant.
- Student reads only see `is_published = true` and never receive
  `solution_json`; grading happens server-side on submit.
- `mcq` and `true_false_trap` compare the exact solution value; `fill_blank`
  strips whitespace and folds Arabic `ي`/`ك` to Persian `ی`/`ک` before comparing
  against `accepted_answers`; `diagram_label` compares whole dicts.
- A wrong answer upserts one `drill_auto` card per `(tenant, student, drill
  item)`. Existing cards are rewound (`repetitions = 0`, `interval_days = 0`,
  `next_review_at = NULL`) and re-tagged, never duplicated.

### Teacher management and cohort analytics

- `GET /api/v1/drills/manage` returns every drill in the caller's tenant, drafts
  included, joined with `COUNT(drill_items.id)` and ordered newest first.
  Declared before `GET /drills/{drill_id}` so `/manage` is never parsed as a
  UUID.
- `DELETE /api/v1/drills/{drill_id}/items/{item_id}` is teacher/admin-only and
  tenant-scoped. Attached `drill_auto` mistake cards are detached
  (`source_drill_item_id = NULL`) rather than cascaded away.
- `GET /api/v1/analytics/cohort-weakness` aggregates `mistake_cards` by
  `curriculum_node_id`, joined to `curriculum_nodes.title_fa`. It counts
  distinct affected students, due cards (`next_review_at IS NULL OR <= now`),
  rounds `AVG(ease_factor)` to two decimals, and builds an
  `error_tag_breakdown` map before sorting by total mistakes descending.
- Every analytics and management query filters on the caller's `tenant_id`; the
  role guard rejects students before any rows are read.
- Frontend `/teacher/*` routes sit behind `RequireTeacher`, which redirects
  students to `/drills`. The bottom navigation only adds the teacher tab for
  `teacher`/`admin` users.

### Background jobs (`app/workers/arq_worker.py`)

`WorkerSettings` registers a single `send_daily_due_reminders` coroutine and a
daily cron at 06:00 UTC. The task:

1. selects active tenants with `bale_bot_token_encrypted` and decrypts each
   token (undecryptable tenants are logged and skipped);
2. finds students with `role = student`, a `bale_user_id`, and at least one due
   card, grouped with `COUNT(mistake_cards.id)`;
3. claims `reminder:sent:{tenant_id}:{user_id}:{YYYY-MM-DD}` with Redis
   `SET NX EX 72000`, skipping already-sent students;
4. sends the Persian due-count message with an inline `web_app` button to
   `{MINI_APP_BASE_URL}/review?tenant={slug}`;
5. counts `sent` / `skipped` / `failed`, logging `BaleAPIError` and HTTP errors
   without aborting the tenant batch.

The function accepts an optional `AsyncSession` and uses `ctx["redis"]` when
present, which lets the test suite run it inside the same rolled-back
transaction and Redis client as the API fixtures.

### Media keys (`app/services/storage.py`)

boto3 signs URLs locally with SigV4, so no network call happens in the request:

```text
mistake_photo  tenants/{tenant_id}/users/{user_id}/mistakes/{uuid}.{ext}
drill_asset    tenants/{tenant_id}/drills/{uuid}.{ext}
```

Upload URLs live 300 s and pin `ContentType` in the signature (a PUT with a
different header is rejected by S3); download URLs live 900 s. Only `image/jpeg`,
`image/png` and `image/webp` are accepted.

## Migrations

- `alembic/env.py` is async and injects `settings.database_url`, so no URL lives
  in `alembic.ini`.
- Autogenerate is the normal path; review the generated file before applying.
- PostgreSQL enum types are **not** dropped by autogenerated `downgrade()` —
  `DROP TYPE` statements were added by hand to the initial migration and must be
  added again whenever a migration creates a new enum.
- `alembic check` is the quick way to prove models and database agree.

## Testing strategy

Tests run against the real compose stack instead of SQLite, because the schema
depends on PostgreSQL-specific features (partial indexes, native enums, JSONB).
`db_session` opens one connection, starts an outer transaction and binds the
session with `join_transaction_mode="create_savepoint"`, so each test can commit
freely and is still rolled back at teardown. `NullPool` prevents connection
reuse from leaking state between tests.
