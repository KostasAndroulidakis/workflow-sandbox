# workflow-sandbox

The reading list app: a PostgreSQL database, an API (Python, FastAPI) and a web app (TypeScript, React, Vite).

## Requirements

- Docker with Compose
- uv
- Node.js with npm
- GNU Make

## Configuration

Ports and database credentials live in `.env`. The first `make` command creates it from `.env.example`; change the
values in `.env` if a port is already taken on your machine.

## Start everything

```sh
make install   # backend and frontend dependencies, end-to-end test dependencies and Playwright's Chromium
make db        # start PostgreSQL and wait until it accepts connections
make migrate   # apply the database migrations
make api       # start the API (keep it running)
make web       # in a second terminal: start the web app (keep it running)
```

Open `http://localhost:<WEB_PORT>`, with the `WEB_PORT` set in `.env`. The page shows whether the API and the database are
reachable. `make db-stop` stops PostgreSQL and keeps its data.

## Checks

Stop `make api` and `make web` (Ctrl+C) before `make check-e2e` or `make check`: the end-to-end test starts its
own API and web app on the same ports.

| Command | What it runs |
| --- | --- |
| `make check-backend` | ruff lint and format check, mypy, the backend unit tests (no Docker needed) |
| `make check-frontend` | ESLint, the TypeScript type check, the frontend unit tests, the production build |
| `make check-database` | starts PostgreSQL, migrates, runs the backend tests that need the database |
| `make check-e2e` | starts PostgreSQL, migrates, type-checks the end-to-end code, starts the API and the web app, runs the Playwright test in Chromium |
| `make check` | all four, in that order |
