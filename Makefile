# Konkoor platform - common tasks.
#
# Backend commands run from backend/ using the project virtualenv that
# `uv sync` (or `python -m venv .venv`) creates. Override with e.g.
#   make test VENV=.venv
VENV ?= backend/.venv
BIN  := $(CURDIR)/$(VENV)/bin
PORT ?= 8000

.DEFAULT_GOAL := help
.PHONY: help env up down restart logs ps migrate downgrade revision check seed test dev worker health install clean frontend-install frontend-dev frontend-test frontend-build

help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

env: ## Create .env from the template if missing
	@test -f .env || (cp .env.example .env && echo "created .env from .env.example")

install: env ## Install backend dependencies into backend/.venv
	cd backend && uv sync

up: env ## Start Postgres, Redis and object storage
	docker compose up -d

down: ## Stop the stack (data volumes are kept)
	docker compose down

restart: ## Restart the stack
	docker compose restart

logs: ## Tail infrastructure logs
	docker compose logs -f --tail=100

ps: ## Show container status and health
	docker compose ps

migrate: ## Apply all pending migrations
	cd backend && $(BIN)/alembic upgrade head

downgrade: ## Roll back one migration (make downgrade REV=base for all)
	cd backend && $(BIN)/alembic downgrade $(or $(REV),-1)

revision: ## Autogenerate a migration (make revision MSG="add table")
	@test -n "$(MSG)" || (echo 'usage: make revision MSG="message"' && exit 1)
	cd backend && $(BIN)/alembic revision --autogenerate -m "$(MSG)"

check: ## Verify models and database schema agree
	cd backend && $(BIN)/alembic check

seed: ## Load idempotent reference data
	cd backend && $(BIN)/python scripts/seed.py

test: ## Run the test suite (stack must be up and migrated)
	cd backend && $(BIN)/python -m pytest

dev: ## Run the API with autoreload on PORT (default 8000)
	cd backend && $(BIN)/uvicorn app.main:app --reload --port $(PORT)

worker: ## Run the ARQ worker (daily Bale review reminders)
	cd backend && $(BIN)/arq app.workers.arq_worker.WorkerSettings

health: ## Check the running API
	@curl -fsS "http://localhost:$(PORT)/health" || \
		(echo "\nAPI not reachable on port $(PORT) - is 'make dev' running?" && exit 1)

frontend-install: ## Install frontend dependencies
	cd frontend && npm install

frontend-dev: ## Run the Vite Mini App dev server (default :5173)
	cd frontend && npm run dev

frontend-test: ## Run the frontend Vitest suite
	cd frontend && npm run test

frontend-build: ## Type-check and build the production frontend bundle
	cd frontend && npm run build

clean: ## Remove Python caches
	find backend -type d -name __pycache__ -prune -exec rm -rf {} +
	rm -rf backend/.pytest_cache
