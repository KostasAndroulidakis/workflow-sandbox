# Every command of the project. Values come from .env, created from .env.example on first run.
include .env
export

DATABASE_URL := postgresql+psycopg://$(POSTGRES_USER):$(POSTGRES_PASSWORD)@localhost:$(POSTGRES_PORT)/$(POSTGRES_DB)

BACKEND := uv run --directory backend

.PHONY: install db db-stop api check-backend

.env:
	cp .env.example .env

db:
	docker compose up --detach --wait db

db-stop:
	docker compose stop db

install:
	uv sync --directory backend --locked

api:
	$(BACKEND) uvicorn reading_list.main:app --reload --reload-dir src --port $(API_PORT)

check-backend:
	$(BACKEND) ruff check
	$(BACKEND) ruff format --check
	$(BACKEND) mypy
	$(BACKEND) pytest -rf -m "not database"
