# Every command of the project. Values come from .env, created from .env.example on first run.
include .env
export

DATABASE_URL := postgresql+psycopg://$(POSTGRES_USER):$(POSTGRES_PASSWORD)@localhost:$(POSTGRES_PORT)/$(POSTGRES_DB)

BACKEND := uv run --directory backend
FRONTEND := npm --prefix frontend run
# The checks need no ports: only the development server reads them.
FRONTEND_WITHOUT_PORTS := env -u WEB_PORT -u API_PORT $(FRONTEND)
E2E := cd e2e && npx

.PHONY: install db db-stop migrate api web check check-backend check-frontend check-database check-e2e

.env:
	cp .env.example .env

db:
	docker compose up --detach --wait db

db-stop:
	docker compose stop db

install:
	uv sync --directory backend --locked
	npm --prefix frontend ci
	npm --prefix e2e ci
	$(E2E) playwright install chromium

migrate: db
	$(BACKEND) alembic upgrade head

api:
	$(BACKEND) uvicorn reading_list.main:app --reload --reload-dir src --port $(API_PORT)

web:
	$(FRONTEND) dev

check: check-backend check-frontend check-database check-e2e
.NOTPARALLEL: check

check-backend:
	$(BACKEND) ruff check
	$(BACKEND) ruff format --check
	$(BACKEND) mypy
	$(BACKEND) pytest -rf -m "not database"

check-frontend:
	$(FRONTEND_WITHOUT_PORTS) lint
	$(FRONTEND_WITHOUT_PORTS) typecheck
	$(FRONTEND_WITHOUT_PORTS) test
	$(FRONTEND_WITHOUT_PORTS) build

check-database: migrate
	$(BACKEND) pytest -rf -m database

check-e2e: migrate
	$(E2E) tsc
	$(E2E) playwright test
