# Plan: Project skeleton: database, API and web app run end to end

- Issue: #1
- Version: v0.1.0
- Branch: `1-project-skeleton`
- Layers: database, backend, frontend, e2e, docs

## What changes

Three layers and one entry point for every command:

- **Database**: PostgreSQL in Docker Compose (`compose.yaml`), with a health check so "started" means "accepting
  connections".
- **Backend** (`backend/`): FastAPI, managed with uv. One endpoint, `GET /api/health`, runs `SELECT 1` through a
  synchronous SQLAlchemy engine (psycopg 3 driver) with a connect timeout. Alembic holds the migrations; the first
  one is empty.
- **Frontend** (`frontend/`): React + TypeScript on Vite, managed with npm. The page calls `/api/health` and shows
  two lines, one for the API and one for the database. The Vite dev server proxies `/api` to the API, so the browser
  talks to one origin and the API needs no CORS setup.
- **End to end** (`e2e/`): Playwright (Chromium only) starts the API and the web app, opens the page and reads the
  two lines, against the real database.
- **Commands**: a root `Makefile` is the single place every command lives (start, migrate, checks). Ports and
  database credentials are declared once in `.env` (copied from the committed `.env.example`); the Makefile exports
  them and builds `DATABASE_URL` once, Compose reads the same file.

### The health contract

| Situation | Status | Body |
| --- | --- | --- |
| Database answers `SELECT 1` | 200 | `{"database": "reachable"}` |
| Database does not answer within the connect timeout | 503 | `{"database": "unreachable"}` |

### What the page shows

| Situation | API line | Database line |
| --- | --- | --- |
| Request not finished yet | `API: checking` | `Database: checking` |
| Response body is `{"database": "reachable"}` | `API: reachable` | `Database: reachable` |
| Response body is `{"database": "unreachable"}` | `API: reachable` | `Database: unreachable` |
| Request fails, or the body is not a health body | `API: unreachable` | `Database: unknown` |

The API counts as reachable only when the body parses as a health body: when the API is down, the Vite proxy still
answers with an error page of its own.

## Options not taken

- Async SQLAlchemy engine: nothing in this item needs concurrency; it would add an async driver setup and async
  tests. Revisit when an endpoint holds a connection across slow work.
- Raw psycopg without SQLAlchemy: Alembic needs SQLAlchemy anyway, so it would be a second way to reach the database.
- CORS on the API with an absolute API URL in the browser: one more setting to keep in step in two layers; the dev
  proxy avoids it. Revisit at deployment (out of scope).
- Running the API and the web app as Compose services: slower edit-run loop and two Dockerfiles nobody asked for;
  the issue asks Compose for PostgreSQL only.
- A settings library (pydantic-settings): the backend reads one variable, `DATABASE_URL`; revisit when it reads several.
- Health always 200 with the state only in the body: see question 2.
- Migration and database tests inside the backend unit checks: the unit checks would then need Docker running.

## Files

Root:

- `.gitignore`: `.env`, `.venv/`, `__pycache__/`, tool caches, `node_modules/`, `dist/`, Playwright reports.
- `.env.example`: `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT`, `API_PORT`, `WEB_PORT`
  with local development values. The only place these values are declared.
- `compose.yaml`: one service, `db`, on a pinned PostgreSQL major version, reading the `POSTGRES_*` variables,
  publishing `POSTGRES_PORT`, with a `pg_isready` health check and a named volume.
- `Makefile`: creates `.env` from `.env.example` when missing, includes and exports it, builds `DATABASE_URL`.
  Targets: `install`, `db` (`docker compose up --detach --wait db`), `db-stop`, `migrate`, `api`, `web`,
  `check-backend`, `check-frontend`, `check-database`, `check-e2e`, `check` (all four, in that order).
- `README.md`: requirements (Docker, uv, Node), how to start everything, how to run every check.

Backend (`backend/`):

- `pyproject.toml`, `uv.lock`: package `reading_list`; runtime dependencies fastapi, uvicorn, sqlalchemy, psycopg,
  alembic; development dependencies ruff, mypy, pytest, httpx2. Ruff line length 120, mypy `strict`, a pytest
  marker `database`, and pytest `filterwarnings = ["error"]`, so a warning fails the test that raises it;
  a warning that must stay is listed there by name, with the reason.
- `src/reading_list/settings.py`: `database_url() -> str`, reads `DATABASE_URL` and fails with a clear message
  when it is missing.
- `src/reading_list/database.py`: the engine (connect timeout as a named constant) and
  `is_database_reachable(engine: Engine) -> bool`, which runs `SELECT 1` and returns `False` on a connection error.
- `src/reading_list/health.py`: the router with `GET /api/health`; it gets the probe through a FastAPI dependency,
  so tests replace it without a database.
- `src/reading_list/main.py`: creates the app and includes the router.
- `alembic.ini`, `migrations/env.py`, `migrations/script.py.mako`: Alembic, taking its URL from `settings.database_url()`.
- `migrations/versions/0001_initial.py`: empty `upgrade` and `downgrade`.
- `tests/test_health.py`, `tests/test_database.py`, `tests/test_migrations.py`: the tests below.

Frontend (`frontend/`):

- `package.json`, `package-lock.json`: scripts `dev`, `lint`, `typecheck`, `test`, `build`; dependencies react,
  react-dom; development dependencies vite, typescript, eslint with typescript-eslint, vitest, jsdom,
  @testing-library/react.
- `tsconfig.json` (`strict`), `eslint.config.js`, `index.html`.
- `vite.config.ts`: dev server on `WEB_PORT`, proxy `/api` to `http://localhost:API_PORT`, Vitest on jsdom.
- `src/main.tsx`, `src/App.tsx`: mount the page; the page is a heading and the health component.
- `src/utilities/fetchHealth.ts`: `fetchHealth(): Promise<Health>`, the one place that knows the endpoint path and
  turns a response into the four states of the table above.
- `src/components/HealthStatus.tsx`: calls `fetchHealth` once on mount and renders the two lines.
- `src/components/HealthStatus.test.tsx`: the tests below.

End to end (`e2e/`):

- `package.json`, `package-lock.json`: @playwright/test and typescript only.
- `playwright.config.ts`: Chromium only; starts `make api` and `make web` from the repository root and waits for
  each; base URL from `WEB_PORT`.
- `tests/health.spec.ts`: the test below.

## Acceptance tests

| Done when | Test name | Layer | Behaviour checked |
| --- | --- | --- | --- |
| One command starts PostgreSQL | `test_probe_returns_true_against_running_database` (`database` marker) | database | After `make db`, `is_database_reachable` on the engine built from `DATABASE_URL` returns `True`. |
| API answers a health request reporting the database | `test_health_reports_database_reachable` | unit | Probe replaced to return `True`: `GET /api/health` is 200 and the JSON equals `{"database": "reachable"}`. |
| 〃 | `test_health_reports_database_unreachable` | unit | Probe replaced to return `False`: `GET /api/health` is 503 and the JSON equals `{"database": "unreachable"}`. |
| 〃 | `test_probe_returns_false_when_nothing_listens` | unit | `is_database_reachable` on an engine whose URL points at `127.0.0.1` port 1 returns `False` and raises nothing. |
| Migrations exist and run from one command | `test_database_is_at_head_revision` (`database` marker) | database | After `make migrate`, the revision stored in the database equals the head revision of `migrations/`, and that head is `0001`. |
| Page shows whether API and database are reachable | `shows both reachable when the health body says reachable` | unit | `fetch` stubbed with 200 `{"database": "reachable"}`: the texts `API: reachable` and `Database: reachable` are in the document. |
| 〃 | `shows the database unreachable when the health body says unreachable` | unit | `fetch` stubbed with 503 `{"database": "unreachable"}`: `API: reachable` and `Database: unreachable`. |
| 〃 | `shows the API unreachable when the request fails` | unit | `fetch` stubbed to reject: `API: unreachable` and `Database: unknown`. |
| 〃 | `shows the API unreachable when the body is not a health body` | unit | `fetch` stubbed with 502 and an HTML body: `API: unreachable` and `Database: unknown`. |
| One command per layer runs its checks | (the commands in Checks) | all | `make check-backend` and `make check-frontend` exit 0 on the top commit, and exit non-zero when any tool in them fails. |
| One end-to-end test sees the "reachable" state | `page shows the API and the database reachable` | end-to-end | With the database up and migrated, the browser opens `/` and both `API: reachable` and `Database: reachable` (exact text) become visible. No request is mocked. |
| README says how to start and check | none (documentation) | docs | QA follows the README on a clean clone: every command in it exists in the Makefile and does what the README says. |

The test that fails without the change: `page shows the API and the database reachable`. It needs every layer:
without the database the API line is right and the database line reads `unreachable`; without the API or the proxy
the API line reads `unreachable`.

## Checks

Fast checks, on every commit that touches the layer:

- `make check-backend`: `ruff check`, `ruff format --check`, `mypy`, `pytest -m "not database"`. Needs no Docker.
- `make check-frontend`: `npm run lint`, `npm run typecheck`, `npm run test`, `npm run build`.

The whole set, once on the top commit:

- `make check`: the two above, then `make check-database` (`db`, `migrate`, `pytest -m database`) and
  `make check-e2e` (`db`, `migrate`, `playwright test`).

## Commits

1. Add PostgreSQL with Docker Compose and the Makefile (`.gitignore`, `.env.example`, `compose.yaml`, `Makefile`
   with `db` and `db-stop`).
2. Add the API with a health endpoint (backend package, unit tests, `install`, `api`, `check-backend`).
3. Add database migrations (Alembic, the empty first migration, the `database` tests, `migrate`, `check-database`).
4. Add the web app with the health page (frontend, unit tests, `web`, `check-frontend`).
5. Add the end-to-end health test (`e2e/`, `check-e2e`, `check`).
6. Describe how to start and check everything in the README.

## Questions

1. **Where do the commands live?** (a) A root `Makefile`; (b) `just`; (c) each layer's own tool only
   (`npm run`, a shell script for the backend). Recommended: (a). Make is already on every developer machine and
   one file holds every command and the shared variables; its syntax is the price. (b) reads better but is one more
   tool to install.
2. **Status of the health request when the database is unreachable?** (a) 503 with the same body shape; (b) always
   200. Recommended: (a). Anything that only looks at the status (a probe, a load balancer later) gets the right
   answer; the page reads the body in both cases, so it costs nothing now.
3. **Where does the end-to-end test live?** (a) Its own `e2e/` package at the root; (b) inside `frontend/`.
   Recommended: (a). The test belongs to no single layer and the frontend checks stay free of browser downloads;
   the price is a second small `package-lock.json`.
