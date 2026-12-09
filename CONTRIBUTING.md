# Contributing

## Set up

```bash
cp .env.example .env
docker compose up -d
cd backend
uv sync
alembic upgrade head
python scripts/seed.py
pytest
```

See [`README.md`](README.md) for prerequisites and the full command list.

## Workflow

1. Branch from `main`: `feat/<topic>`, `fix/<topic>`, `docs/<topic>`, `chore/<topic>`.
2. Keep commits focused; write the subject in the imperative mood
   (`add drill publish endpoint`, not `added ...`), ≤ 72 characters.
3. Run the checks that your change can break (see below) before opening a PR.
4. Update documentation in the same commit as the change it describes:
   - endpoints or ports → [`docs/URL_CATALOGUE.md`](docs/URL_CATALOGUE.md)
   - schema or layering → [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
   - notable work/decisions → [`docs/SESSION_NOTES.md`](docs/SESSION_NOTES.md)
   - user-visible changes → [`CHANGELOG.md`](CHANGELOG.md)

## Code conventions

- **Python 3.12+**, fully type-annotated. Use `Mapped[...]` / `mapped_column` for
  models, not the legacy `Column` style.
- **Everything async.** Never introduce a synchronous SQLAlchemy session or
  blocking I/O in a request path.
- Import `Base` from `app.models.base`; read configuration only from
  `app.core.config.settings`.
- Keep tenant scoping explicit: any query over `users`, `drills`, `drill_items`,
  `mistake_cards` or `review_logs` must filter by `tenant_id`.
- Persist timestamps in UTC with `timestamptz`; use the `utcnow()` helper.
- Store S3 object keys, not absolute URLs — the public endpoint is configuration.
- Identifiers, comments and docstrings in English; Persian belongs in
  user-facing content (`title_fa`, seeded curriculum, bot messages).
- Follow the surrounding file's style. There is no linter/formatter configured
  yet; if you add one (`ruff`), wire it into the checks below and CI.

## Schema changes

1. Edit or add the model, and import it in `app/models/__init__.py`.
2. `alembic revision --autogenerate -m "describe_change"` and **review** the file.
3. If the migration creates an enum, add `DROP TYPE` statements to `downgrade()`.
4. Verify both directions: `alembic upgrade head`, `alembic downgrade -1`,
   `alembic upgrade head`.
5. `alembic check` must report no pending operations.
6. Add or update a test in `backend/tests/test_schema.py` for new constraints,
   cascades or defaults.

## Checks before submitting

| Change | Minimum checks |
| --- | --- |
| Docs only | Proofread; verify commands and URLs still match the code |
| Models/migrations | `alembic check`, upgrade + downgrade round-trip, `pytest` |
| App code | `pytest`, plus a manual call of the affected endpoint |
| Compose/infra | `docker compose config`, `docker compose up -d`, `make health` |

Tests require the compose stack running and migrated; they roll back their own
data but not the schema.

## Reporting issues

Open an issue at <https://github.com/hoseinAkbari97/kkr/issues> with the phase,
what you expected, what happened, and the exact command output (redact secrets
and any `.env` values).
