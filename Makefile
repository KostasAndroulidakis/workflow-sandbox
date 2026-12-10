# Every command of the project. Values come from .env, created from .env.example on first run.
include .env
export

DATABASE_URL := postgresql+psycopg://$(POSTGRES_USER):$(POSTGRES_PASSWORD)@localhost:$(POSTGRES_PORT)/$(POSTGRES_DB)

.PHONY: db db-stop

.env:
	cp .env.example .env

db:
	docker compose up --detach --wait db

db-stop:
	docker compose stop db
