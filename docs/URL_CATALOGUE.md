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
| Redis (workers) | `redis://localhost:6379/1` | none | `ARQ_REDIS_URL`, reserved for `arq` |
| S3 API (MinIO/Silo) | <http://localhost:9000> | `minioadmin` / `minioadmin` | `S3_ENDPOINT_URL` |
| S3 console | <http://localhost:9001> | `minioadmin` / `minioadmin` | bucket/admin UI |
| S3 health probe | <http://localhost:9000/minio/health/live> | none | used by the compose healthcheck |
| Media bucket | `s3://konkoor-media` | — | created by `minio-init`, anonymous read enabled for development |
| Media object path | `http://localhost:9000/konkoor-media/<key>` | — | pattern for `S3_PUBLIC_ENDPOINT_URL` + key |

Inside the compose network the equivalents are `postgres:5432`, `redis:6379` and
`http://minio:9000`.

## Backend API (local)

Started with `uvicorn app.main:app --port 8000` from `backend/`.

| Endpoint | Method | Purpose |
| --- | --- | --- |
| <http://localhost:8000/health> | `GET` | readiness: checks Postgres and Redis, `200` when both are ok, `503` otherwise |
| <http://localhost:8000/docs> | `GET` | Swagger UI (FastAPI) |
| <http://localhost:8000/redoc> | `GET` | ReDoc |
| <http://localhost:8000/openapi.json> | `GET` | OpenAPI 3 schema |

Phase 1 exposes no business endpoints. Add them here (and in the Swagger tags)
as later phases land.

## Third-party services

| Service | URL | Used for |
| --- | --- | --- |
| Bale Bot API | `https://tapi.bale.ai` (`BALE_API_BASE_URL`) | bot messages and webhook registration — Phase 2, unused today |
| Bale webhook (planned) | `https://<public-host>/api/v1/bale/webhook/<tenant_slug>` | inbound updates; path is a proposal, finalize in Phase 2 |
| PyPI | <https://pypi.org/> | Python dependencies (`uv.lock`) |
| Docker Hub | <https://hub.docker.com/> | `postgres:16-alpine`, `redis:7-alpine`, `pgsty/silo`, `pgsty/mc` |
| FastAPI docs | <https://fastapi.tiangolo.com/> | framework documentation |
| SQLAlchemy 2.0 docs | <https://docs.sqlalchemy.org/en/20/> | ORM documentation |
| Alembic docs | <https://alembic.sqlalchemy.org/> | migration documentation |

### Placeholder hostnames

No deployment environment exists yet. When one is created, record it here:

| Environment | API base URL | Frontend URL |
| --- | --- | --- |
| Local | `http://localhost:8000` | `http://localhost:3000` (Phase 4, not built) |
| Staging | *TBD* | *TBD* |
| Production | *TBD* | *TBD* |
