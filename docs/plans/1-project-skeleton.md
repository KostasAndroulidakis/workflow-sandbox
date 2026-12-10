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
  synchronous SQLAlchemy engine (psycopg 3 driver) and answers within a deadline whatever the database does. Alembic
  holds the migrations; the first one is empty.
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
| Database does not answer within `DATABASE_TIMEOUT_SECONDS` | 503 | `{"database": "unreachable"}` |

One named constant, `DATABASE_TIMEOUT_SECONDS` (2), bounds every way the database can fail to answer:

- **No connection yet**: libpq's `connect_timeout` in `connect_args`.
- **Pool exhausted**: the engine's `pool_timeout`; the `sqlalchemy.exc.TimeoutError` it raises counts as unreachable.
- **A connection that stops answering** (pooled or new, in the pre-ping or in `SELECT 1`): a client-side deadline.
  The probe does its database work in a daemon worker thread and waits for it at most `DATABASE_TIMEOUT_SECONDS`;
  with no result by then it returns `False`. The worker handles its own late result or error, so nothing is raised
  after the deadline.

A worker that is still waiting holds one pooled connection, so at most `POOL_SIZE + POOL_MAX_OVERFLOW` workers can
wait at once (both named constants, passed to the engine); further probes end at the pool timeout. When the
database answers again the waiting workers finish and return their connections.

### What the page shows

| Situation | API line | Database line |
| --- | --- | --- |
| Request not finished yet | `API: checking` | `Database: checking` |
| Response body is `{"database": "reachable"}` | `API: reachable` | `Database: reachable` |
| Response body is `{"database": "unreachable"}` | `API: reachable` | `Database: unreachable` |
| Request fails, the body is not JSON, or the JSON is not a health body | `API: unreachable` | `Database: unknown` |

A health body is a JSON object whose `database` is `"reachable"` or `"unreachable"`. The API counts as reachable
only when the body is one: when the API is down, the Vite proxy still answers with an error page of its own, and a
wrong path answers with JSON of another shape.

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
- `readPort` in a root `shared/` folder: outside both npm packages it has no `package.json`, so Vite's config
  loader warns that it loads it as CommonJS, and the frontend's `eslint .` does not reach it; it would need a
  package and a lint setup of its own. Revisit when something outside `frontend/` and `e2e/` reads the ports.
- An npm workspace with a shared package: a root `package.json` and one lockfile for a seven-line function.
- A server-side `statement_timeout` for the probe: the server enforces it, and the server is what stopped answering.
- `tcp_user_timeout` in `connect_args`: it acts on data the other side does not acknowledge; with a paused
  container the kernel is expected to keep acknowledging (reasoned, not measured). Revisit at deployment, for a
  database host that disappears from the network.
- No pool for the probe (`NullPool`): it removes the pooled path but leaves a query on a new connection unbounded.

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
- `src/reading_list/database.py`: the constants `DATABASE_TIMEOUT_SECONDS`, `POOL_SIZE` and `POOL_MAX_OVERFLOW`;
  the engine (pre-ping, connect timeout, pool timeout, pool size and overflow from those constants); and
  `is_database_reachable(engine: Engine) -> bool`, which runs `SELECT 1` in a worker thread under the deadline and
  returns `False` on a connection error, a pool timeout or a missed deadline.
- `src/reading_list/health.py`: the router with `GET /api/health`; it gets the probe through a FastAPI dependency,
  so tests replace it without a database.
- `src/reading_list/main.py`: creates the app and includes the router.
- `alembic.ini`, `migrations/env.py`, `migrations/script.py.mako`: Alembic, taking its URL from `settings.database_url()`.
- `migrations/versions/0001_initial.py`: empty `upgrade` and `downgrade`.
- `tests/test_health.py`, `tests/test_database.py`, `tests/test_migrations.py`: the tests below.
- `tests/conftest.py`: the `stalling_proxy` fixture, a TCP forwarder on a free `127.0.0.1` port in front of the
  PostgreSQL of `DATABASE_URL`. It gives the URL that goes through it and `stall(seconds)`: for that long it keeps
  every socket open and forwards nothing in either direction, then forwards what it held.

Frontend (`frontend/`):

- `package.json`, `package-lock.json`: scripts `dev`, `lint`, `typecheck`, `test`, `build`; dependencies react,
  react-dom; development dependencies vite, typescript, eslint with typescript-eslint, vitest, jsdom,
  @testing-library/react.
- `tsconfig.json` (`strict`, `allowImportingTsExtensions`; includes `readPort.ts`), `eslint.config.js`, `index.html`.
- `readPort.ts`: `readPort(name: string): number`, the one function that reads a port from the environment the
  Makefile exports and fails with a clear message when it is missing. It sits beside `vite.config.ts`, not in
  `src/`: it runs in Node when a configuration loads, never in the browser.
- `vite.config.ts`: dev server on `WEB_PORT`, proxy `/api` to `http://localhost:API_PORT`, Vitest on jsdom; the
  ports come from `import { readPort } from "./readPort.ts"`.
- `src/main.tsx`, `src/App.tsx`: mount the page; the page is a heading and the health component.
- `src/utilities/fetchHealth.ts`: `fetchHealth(): Promise<Health>`, the one place that knows the endpoint path and
  turns a response into the four states of the table above.
- `src/components/HealthStatus.tsx`: calls `fetchHealth` once on mount and renders the two lines.
- `src/components/HealthStatus.test.tsx`: the tests below.

End to end (`e2e/`):

- `package.json`, `package-lock.json`: @playwright/test and typescript only.
- `playwright.config.ts`: Chromium only; starts `make api` and `make web` from the repository root and waits for
  each; base URL from `WEB_PORT`. The ports come from `import { readPort } from "../frontend/readPort.ts"`: the
  end-to-end package already depends on the web app it starts, and the frontend checks lint and type-check the one
  copy.
- `tests/health.spec.ts`: the test below.

## Acceptance tests

| Done when | Test name | Layer | Behaviour checked |
| --- | --- | --- | --- |
| One command starts PostgreSQL | `test_probe_returns_true_against_running_database` (`database` marker) | database | After `make db`, `is_database_reachable` on the engine built from `DATABASE_URL` returns `True`. |
| API answers a health request reporting the database | `test_health_reports_database_reachable` | unit | Probe replaced to return `True`: `GET /api/health` is 200 and the JSON equals `{"database": "reachable"}`. |
| 〃 | `test_health_reports_database_unreachable` | unit | Probe replaced to return `False`: `GET /api/health` is 503 and the JSON equals `{"database": "unreachable"}`. |
| 〃 | `test_probe_returns_false_when_nothing_listens` | unit | `is_database_reachable` on an engine whose URL points at `127.0.0.1` port 1 returns `False` and raises nothing. |
| 〃 | `test_probe_returns_false_within_deadline_when_pooled_connection_stops_answering` (`database` marker) | database | Engine from `create_database_engine` on the `stalling_proxy` URL. One probe returns `True` and leaves a pooled connection. After `stall(3 × DATABASE_TIMEOUT_SECONDS)` the next probe returns `False` in less than `DATABASE_TIMEOUT_SECONDS + TIMING_MARGIN_SECONDS` (1, a constant of the tests). Once the stall is over a probe returns `True` again. |
| 〃 | `test_probe_returns_false_within_deadline_when_pool_is_exhausted` (`database` marker) | database | Engine from `create_database_engine(database_url())`, with `POOL_SIZE + POOL_MAX_OVERFLOW` connections checked out and held by the test. A probe returns `False`, raises nothing, in less than `DATABASE_TIMEOUT_SECONDS + TIMING_MARGIN_SECONDS`. After the connections are returned a probe returns `True`. |
| Migrations exist and run from one command | `test_database_is_at_head_revision` (`database` marker) | database | After `make migrate`, the revision stored in the database equals the head revision of `migrations/`, and that head is `0001`. |
| Page shows whether API and database are reachable | `shows both reachable when the health body says reachable` | unit | `fetch` stubbed with 200 `{"database": "reachable"}`: the texts `API: reachable` and `Database: reachable` are in the document. |
| 〃 | `shows the database unreachable when the health body says unreachable` | unit | `fetch` stubbed with 503 `{"database": "unreachable"}`: `API: reachable` and `Database: unreachable`. |
| 〃 | `shows the API unreachable when the request fails` | unit | `fetch` stubbed to reject: `API: unreachable` and `Database: unknown`. |
| 〃 | `shows the API unreachable when the body is not a health body` | unit | `fetch` stubbed with 502 and an HTML body: `API: unreachable` and `Database: unknown`. |
| 〃 | `shows the API unreachable when the JSON body has no database state` | unit | `fetch` stubbed with 404 and the JSON `{"detail": "Not Found"}`: `API: unreachable` and `Database: unknown`. |
| 〃 | `shows the API unreachable when the JSON body has an unknown database state` | unit | `fetch` stubbed with 200 and the JSON `{"database": "maybe"}`: `API: unreachable` and `Database: unknown`. |
| One command per layer runs its checks | (the commands in Checks) | all | `make check-backend` and `make check-frontend` exit 0 on the top commit, and exit non-zero when any tool in them fails. |
| One end-to-end test sees the "reachable" state | `page shows the API and the database reachable` | end-to-end | With the database up and migrated, the browser opens `/` and both `API: reachable` and `Database: reachable` (exact text) become visible. No request is mocked. |
| README says how to start and check | none (documentation) | docs | QA follows the README on a clean clone: every command in it exists in the Makefile and does what the README says. |

The test that fails without the change: `page shows the API and the database reachable`. It needs every layer:
without the database the API line is right and the database line reads `unreachable`; without the API or the proxy
the API line reads `unreachable`.

Without the deadline the two `within_deadline` tests fail and do not hang: the stall ends on its own, so the probe
returns `True` late; the exhausted pool raises `sqlalchemy.exc.TimeoutError` after SQLAlchemy's default 30 seconds.

The two `JSON body` tests are the ones that fail when the health-body check in `fetchHealth.ts` always passes; the
HTML body of the earlier test fails before that check, while it is parsed.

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

Changes after the QA review are fixups of the commit they correct, so the list above stays the history: the probe
deadline in commit 2 and its two `database` tests in commit 3; the two `JSON body` tests and `readPort.ts` in
commit 4; the import in `playwright.config.ts` in commit 5.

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
