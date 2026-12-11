# Plan: Skeleton hardening: QA follow-ups from the first item

- Issue: #3
- Version: v0.1.0
- Branch: `3-skeleton-hardening`
- Layers: database, backend, frontend, e2e, docs

## What changes

Eleven small defects of the skeleton, each fixed where it lives. No endpoint, schema or page changes: `GET
/api/health` keeps its two answers and the page its lines.

- **Migrations** (database): the head test stops naming `0001`. The revision template loses its two unused imports,
  types `down_revision` for a merge, and Alembic formats each new revision with ruff, so a revision made by `alembic
  revision` or `alembic merge` passes every backend check as written.
- **Probe** (backend): the deadline is detected by "no outcome yet", not by catching `TimeoutError`, so an error the
  worker raises reaches the caller whatever its type. The worker function becomes public (`answers_select_one`), so
  the pool timeout is tested without the deadline racing it.
- **Database test helpers** (backend): `StallingProxy` moves to its own module and stalls inside a context manager
  (no timer). Every engine a test makes comes from one fixture that waits for the probe workers, always disposes,
  and collects garbage, so a leaked connection fails the test that leaked it. No test has a `try`/`finally` left.
- **TypeScript** (frontend, e2e): both packages on TypeScript 6. The frontend's configuration splits in two projects:
  `src` without Node types, the configuration files with them. `e2e/` gets a type check that `make check-e2e` runs.
- **Ports** (frontend): Vite reads `WEB_PORT` and `API_PORT` only to start the development server. Vitest gets its
  own configuration file. `make check-frontend` runs with both ports unset, which is the proof.

### The unexplained `PytestUnraisableExceptionWarning`

Reproduced on `origin/main` (`ad8659d`), PostgreSQL 17, psycopg 3.3.10, SQLAlchemy 2.1.10, pytest 9.2.0. The
warning is psycopg's: `BaseConnection.__del__` emits a `ResourceWarning` when a connection is garbage-collected
while still open; `filterwarnings = ["error"]` turns it into an exception inside a deallocator, which pytest reports
as `PytestUnraisableExceptionWarning: Exception ignored while calling deallocator <function BaseConnection.__del__
...>`. Whether a run shows it depends on when the garbage collector runs: inside a test it fails that test, after
the last test it is printed after the summary. Three scratch tests, each ending in `gc.collect()`, give it every
time:

| Situation | Result |
| --- | --- |
| A psycopg connection is dropped without `close()` | the warning |
| An engine is disposed while one of its connections is checked out; the connection is closed afterwards (it returns to the pool `dispose()` replaced, and nobody closes it); the engine is dropped | the warning |
| An engine is disposed while a thread is in the middle of a query on it; the thread ends; the engine is dropped | the warning |
| An engine is dropped, never disposed, while one connection is checked out: the `Connection` object stays referenced | no warning |
| The same, with the checked-out `Connection` object dropped as well | the warning |

So it comes from this code's tests, not from a library: an engine disposed while a probe worker that missed its
deadline still holds a connection. That is the race the engineer's `dispose_when_idle` closed. The run that showed
it used a version of the tests that was force-pushed away, so that exact run cannot be replayed; on `ad8659d`,
30 runs of `python -X dev -m pytest -m database` gave `4 passed` and no warning 30 times. One way to it is left:
`dispose_when_idle` gives up after 3 s with an assertion and then never disposes. The engine fixture below closes
it, and its `gc.collect()` makes any return of the leak fail the test that caused it instead of one run in 28.

## Options not taken

- **Keep the timer in `StallingProxy.stall` and cancel the earlier one** (the issue's wording): two more lines, but
  the stall then ends by the clock, the test sleeps 6 s to outlast it, and a failing test leaves the proxy stalled
  while the engine is torn down. A context manager ends the stall when the block ends, pass or fail. Question 1.
- **Keep `op` and `sa` imported in the template with `# noqa: F401`**: every real migration would carry a
  suppression it does not need. The author of a migration imports what it uses, as in every other file.
- **`per-file-ignores` for `migrations/versions`**: turns the unused-import check off for real migrations too.
- **Make the template itself format-clean instead of the ruff hook**: `repr()` writes single quotes and an empty
  "Revises:" keeps a trailing space; working around both in Mako is more fragile than formatting the file.
- **Assert `engine.pool.timeout() == DATABASE_TIMEOUT_SECONDS`** for the pool timeout: public, but it checks a
  setting, not that an exhausted pool answers in time.
- **A pool timeout shorter than the deadline**, so the pool always answers first: a second constant, and still a
  timing race in the test. Calling the worker function without the deadline has no race.
- **Keep the pre-ping test as a unit test**: only a private attribute shows the setting without a database. The
  behaviour (a connection the server ended is replaced) needs a real server, so the test moves to the database set.
- **TypeScript 7 in both packages**: typescript-eslint 8.75.0, the current release, accepts `typescript >=4.8.4
  <6.1.0`. The frontend cannot move, so `e2e/` comes down to 6.
- **One `tsconfig.json` with `"types": []` and a triple-slash reference in the configuration files**: the reference
  would put Node's globals back into the whole program.
- **A default port when the variable is missing**: a second place that declares the ports; `.env` stays the only one.
- **One `vite.config.ts` that tells Vitest from the dev server by `mode`**: Vitest also runs Vite with the command
  `serve`, so the file would branch on two things. Two files, each with one job.
- **`tsBuildInfoFile` under `node_modules/.tmp`** (the create-vite layout): two more options in two files; one
  `.gitignore` line does the same.
- **`tcp_user_timeout`, a pool for the probe of its own** (second review, follow-ups 1 and 2): issue #4.

## Contract

Nothing crosses a layer boundary in this item: the schema stays empty and the API is unchanged. What the engineers
agree on is the module surfaces below and who owns each shared file.

### API (unchanged)

| Situation | Status | Body |
| --- | --- | --- |
| `probe_database` returns `True` | 200 | `{"database": "reachable"}` |
| `probe_database` returns `False` | 503 | `{"database": "unreachable"}` |

### `reading_list.database`

`create_database_engine(url: str) -> Engine`, `application_engine() -> Engine`, `DATABASE_TIMEOUT_SECONDS`,
`POOL_SIZE` and `POOL_MAX_OVERFLOW` are unchanged.

`answers_select_one(engine: Engine) -> bool` (today `_answers_select_one`; same body). No deadline of its own: the
engine's `pool_timeout` and `connect_timeout` are its only limits.

| Situation | Outcome |
| --- | --- |
| `SELECT 1` answers | `True` |
| `sqlalchemy.exc.OperationalError` (nothing listens, the server ended the connection) | `False` |
| `sqlalchemy.exc.TimeoutError` (no pooled connection within `pool_timeout`) | `False` |
| Any other exception, the builtin `TimeoutError` included | raised |

`is_database_reachable(engine: Engine) -> bool` runs `answers_select_one` in a daemon worker thread, as today.

| Situation | Outcome |
| --- | --- |
| The worker returns within `DATABASE_TIMEOUT_SECONDS` | the worker's `bool` |
| The worker raises within `DATABASE_TIMEOUT_SECONDS` | the same exception, raised to the caller |
| No outcome after `DATABASE_TIMEOUT_SECONDS` | `False`; a late result or error is never raised |

The deadline is decided by whether the future is done (for example `concurrent.futures.wait`), never by catching
`TimeoutError` around `Future.result`.

### Alembic revision template

A file written by `alembic revision -m ...` or `alembic merge ...`, with no edit, passes `ruff check`, `ruff format
--check` and `mypy` under `backend/pyproject.toml`.

- Imports: `from collections.abc import Sequence` only, then `${imports}` when Alembic supplies any.
- `down_revision: str | Sequence[str] | None`. `0001_initial.py` gets the same annotation.
- `backend/alembic.ini` gets a `[post_write_hooks]` section: one hook, type `module`, module `ruff`, options
  `format REVISION_SCRIPT_FILENAME`.

### TypeScript projects

TypeScript `^6.0.3` in `frontend/package.json` and `e2e/package.json`.

| File | Covers | Node types |
| --- | --- | --- |
| `frontend/tsconfig.base.json` | the compiler options both projects share (today's, minus `lib`, `jsx`, `types`) | - |
| `frontend/tsconfig.app.json` | `src`; adds `lib` with DOM, `jsx`, `"types": []` | no |
| `frontend/tsconfig.node.json` | `*.ts` at the package root; `lib` without DOM, `"types": ["node"]` | yes |
| `frontend/tsconfig.json` | `"files": []` and references to the two projects | - |
| `e2e/tsconfig.json` | extends `../frontend/tsconfig.node.json`; includes `playwright.config.ts` and `tests` | yes |

Commands: `npm --prefix frontend run typecheck` is `tsc --build`; `e2e/` has no script, the Makefile runs
`$(E2E) tsc`.

### Ports and Vite

| Command | Reads `WEB_PORT` and `API_PORT` | Without them |
| --- | --- | --- |
| `vite` (the development server, `make web`) | yes, through `readPort` | fails with `readPort`'s message |
| `vite build` | no | works |
| `vitest run` | no (`frontend/vitest.config.ts`; Vitest does not load `vite.config.ts` when it exists) | works |

`frontend/vite.config.ts` exports `defineConfig` with a function: for the command `serve` it returns today's
`server` block, for any other command an empty configuration.

### Shared files

| File | Owner | Lines |
| --- | --- | --- |
| `Makefile` | frontend engineer | `check-frontend` and `check-e2e` only |
| `.gitignore` | frontend engineer | one line under `# Node` |
| `README.md` | frontend engineer | the `make check-e2e` row |
| `backend/tests/test_migrations.py`, `backend/alembic.ini`, `backend/migrations/` | database engineer | all |
| `backend/tests/test_database.py`, `backend/tests/stalling_proxy.py`, `backend/tests/conftest.py` | backend engineer | all |

## Database engineer

Files:

- `backend/tests/test_migrations.py`
  - `test_database_is_at_head_revision`: remove `FIRST_REVISION` and its assertion; assert the head is not `None`
    and the stored revision equals it. No revision identifier is written in the file.
  - New, not marked `database` (they need no server): a fixture builds a script directory in `tmp_path` (a
    `versions` folder and a copy of `backend/migrations/script.py.mako`), loads `Config(ALEMBIC_CONFIG_PATH)`, sets
    its `script_location` to that directory, and writes three revisions with `alembic.command`: one revision, a
    second one with `head="base"` (two heads), then `merge` of `"heads"`. The three tests of the table run
    `sys.executable -m ruff` / `-m mypy` on the `versions` folder with `backend/pyproject.toml` as the
    configuration file and `backend` as the working directory.
- `backend/migrations/script.py.mako`: as in the contract.
- `backend/migrations/versions/0001_initial.py`: the `down_revision` annotation.
- `backend/alembic.ini`: the `[post_write_hooks]` section.

Commits:

1. `Let the migrations test follow the head revision`: the first bullet of `test_migrations.py`.
2. `Make new Alembic revisions pass the backend checks`: the template, `0001_initial.py`, `alembic.ini` and the
   three template tests.

## Backend engineer

Files:

- `backend/tests/stalling_proxy.py` (new): `StallingProxy` and `BUFFER_SIZE_BYTES`, moved from `conftest.py`.
  `stall(seconds)` and the timer go; `stalled()` is a context manager that stops forwarding on entry and resumes on
  exit, also when the block raises. `close()` still resumes and closes every socket.
- `backend/tests/conftest.py`: deleted. Its one fixture moves next to its only user.
- `backend/tests/test_database.py`
  - Imports `StallingProxy` from `stalling_proxy`. Holds the `stalling_proxy` fixture.
  - New fixture `make_engine`, a `Callable[[str], Engine]` that calls `create_database_engine` and remembers the
    engine. On teardown, for each engine: wait until the pool has no checked-out connection, at most
    `DATABASE_TIMEOUT_SECONDS + TIMING_MARGIN_SECONDS`; call `dispose()` whatever the wait gave; then
    `gc.collect()` (a comment says why: a leaked connection must fail here, not in a later test); then, if a
    connection was still checked out when the wait ended, fail the teardown with `a probe worker still holds a
    connection`. Every engine a test in this file creates comes from this fixture.
  - `dispose_when_idle`, `STALL_LENGTH_IN_TIMEOUTS` and every `try`/`finally` in the tests go. The stall test
    runs its deadline assertion inside `with stalling_proxy.stalled():` and asserts `True` after the block. The
    exhausted-pool tests open their held connections through a `contextlib.ExitStack`, inside its block.
  - The timing helper takes the call to time (`Callable[[], bool]`), so the probe tests and the pool-timeout test
    share it: the call returns `False` in less than `DATABASE_TIMEOUT_SECONDS + TIMING_MARGIN_SECONDS`.
  - `test_engine_checks_pooled_connections_before_use` is replaced by the pre-ping test of the table.
  - The new tests of the table.
- `backend/src/reading_list/database.py`: `_answers_select_one` becomes `answers_select_one`;
  `is_database_reachable` as in the contract. Its comments keep saying why (daemon thread, abandoned future).

Commits:

1. `Move StallingProxy to its own test module`: `stalling_proxy.py` with `stalled()`, `conftest.py` deleted, the
   stall test on the context manager.
2. `Dispose test engines in one fixture`: `make_engine`, the `ExitStack`, no `try`/`finally` left.
3. `Test pre-ping by ending a pooled connection`.
4. `Test the pool timeout apart from the probe deadline`: the rename and its test.
5. `Raise a worker's own TimeoutError from the health probe`: `is_database_reachable` and its test.

In the report: the output of the three scratch tests of "The unexplained warning" run on this machine, and of 30
runs of `python -X dev -m pytest -m database` on the top commit.

## Frontend engineer

Files:

- `frontend/tsconfig.base.json`, `tsconfig.app.json`, `tsconfig.node.json` (new), `frontend/tsconfig.json`: as in
  the contract.
- `frontend/package.json`: `"typecheck": "tsc --build"`.
- `.gitignore`: `*.tsbuildinfo` (`tsc --build` writes one per project next to its configuration).
- `frontend/src/nodeTypes.test-d.ts` (new): one `@ts-expect-error` line, with its reason, above a use of the type
  of `process`. While Node types stay out of `src` the line is an error and the directive is satisfied; when they
  reach `src` the directive is unused and `tsc` fails.
- `frontend/vite.config.ts`: imports `defineConfig` from `vite`; the function form of the contract.
- `frontend/vitest.config.ts` (new): today's `test` block, plus `unstubEnvs: true`.
- `frontend/vite.config.test.ts` (new): the three tests of the table; they set and unset the ports with
  `vi.stubEnv`.
- `e2e/package.json`, `e2e/package-lock.json`: `typescript` to `^6.0.3`; add `@types/node` `^26.6.12` (the
  frontend's range).
- `e2e/tsconfig.json` (new): as in the contract.
- `Makefile`
  - `check-frontend`: its four commands run with `WEB_PORT` and `API_PORT` removed from the environment (one
    variable beside `FRONTEND`, for example `env --unset=WEB_PORT --unset=API_PORT $(FRONTEND)`).
  - `check-e2e`: `$(E2E) tsc` before `$(E2E) playwright test`.
- `README.md`: the `make check-e2e` row also says it type-checks the end-to-end code.

Commits:

1. `Keep Node types out of the web app's source`: the four `tsconfig` files, the `typecheck` script, `.gitignore`,
   `nodeTypes.test-d.ts`.
2. `Type-check the end-to-end code with the frontend's TypeScript`: `e2e/`, `check-e2e`, the README row.
3. `Read the ports only for the development server`: `vite.config.ts`, `vitest.config.ts`,
   `vite.config.test.ts`, `check-frontend`.

## Acceptance tests

"DW" numbers the issue's "Done when" lines from 1 to 11, top to bottom. Backend tests marked (database) carry
`@pytest.mark.database`; the others run in `make check-backend`.

| Done when | Test name | Engineer | Layer | Behaviour checked |
| --- | --- | --- | --- | --- |
| DW1 | `test_database_is_at_head_revision` (database) | database | unit | The scripts' head is not `None` and the revision stored in the database equals it. The file names no revision. |
| DW2 | `test_new_revisions_pass_ruff_check` | database | unit | `ruff check` on the three generated revisions exits 0. |
| DW2 | `test_new_revisions_pass_ruff_format_check` | database | unit | `ruff format --check` on the three generated revisions exits 0. |
| DW2 | `test_merge_revision_passes_mypy` | database | unit | The merge revision's `down_revision` is a tuple of two identifiers, and `mypy` on the three generated revisions exits 0. |
| DW3 | `make check-e2e` runs `tsc` in `e2e/` | frontend | check | `tsc` exits 0 on `playwright.config.ts`, `tests/` and the imported `frontend/readPort.ts`; `npx tsc --version` prints 6.x in both packages. |
| DW4 | `frontend/src/nodeTypes.test-d.ts` in `npm run typecheck` | frontend | type check | `process` is not a known name in `src`. |
| DW5 | `build configuration needs no ports` | frontend | unit | With both ports unset, the configuration for the command `build` is `{}`. |
| DW5 | `development server reads its ports from the environment` | frontend | unit | With `WEB_PORT=5199` and `API_PORT=8099`, the configuration for `serve` has `server` equal to `{ port: 5199, strictPort: true, proxy: { "/api": "http://localhost:8099" } }`. |
| DW5 | `development server refuses to start without its ports` | frontend | unit | With both ports unset, the configuration for `serve` throws an error containing `WEB_PORT is not set`. |
| DW5 | `make check-frontend` with the ports unset | frontend | check | `vitest run` and `vite build` exit 0 with neither variable in the environment. |
| DW5 | `page shows the API and the database reachable` (existing) | frontend | end-to-end | Unchanged: the development server still listens on `WEB_PORT` and proxies to `API_PORT`. |
| DW6 | `test_probe_returns_true_after_pooled_connection_was_ended` (database) | backend | unit | An engine connects once and reads `pg_backend_pid()`; a second engine runs `pg_terminate_backend(pid, timeout)` with `DATABASE_TIMEOUT_SECONDS` in milliseconds and gets `True`; then `is_database_reachable` on the first engine is `True`. |
| DW7 | `test_query_returns_false_within_pool_timeout_when_pool_is_exhausted` (database) | backend | unit | With `POOL_SIZE + POOL_MAX_OVERFLOW` connections held, `answers_select_one`, called in the test's own thread, returns `False` in less than `DATABASE_TIMEOUT_SECONDS + TIMING_MARGIN_SECONDS`. |
| DW7 | `test_probe_returns_false_within_deadline_when_pool_is_exhausted` (database, existing) | backend | unit | Unchanged assertions (`False` within the bound while held, `True` after release), on the new helpers. |
| DW8 | `test_probe_raises_error_from_worker`, parametrized over `TimeoutError` and `RuntimeError` | backend | unit | A `do_connect` listener on an engine for `NOTHING_LISTENS_URL` raises the error with a fixed message; `is_database_reachable` raises that type with that message. |
| DW8 | `test_probe_returns_false_when_nothing_listens` (existing) | backend | unit | Unchanged: `OperationalError` is `False`. |
| DW9, DW10 | `test_probe_returns_false_within_deadline_when_pooled_connection_stops_answering` (database, existing) | backend | unit | `True` first; `False` within the bound inside `stalled()`; `True` after the block. No sleep, no `finally`. |
| DW9 | every database test, through `make_engine` | backend | unit | Teardown disposes each engine and fails when a connection is still held or a leaked one is collected. |
| DW11 | none: evidence in the plan and the report | backend | - | See "The unexplained warning". |

The tests that fail without the change:

- `test_new_revisions_pass_ruff_check`: 9 errors on the three revisions, the unused imports (`F401`) among them. `test_new_revisions_pass_ruff_format_check`: three
  files would be reformatted. `test_merge_revision_passes_mypy`: `Incompatible types in assignment (expression has
  type "tuple[str, str]", variable has type "str | None")`.
- `nodeTypes.test-d.ts`: with `"types": ["node"]` in the project that covers `src`, `error TS2578: Unused
  '@ts-expect-error' directive`.
- `build configuration needs no ports`, and `make check-frontend` with the ports unset: `WEB_PORT is not set`.
- `test_probe_returns_true_after_pooled_connection_was_ended`: `False` with `pool_pre_ping` removed.
- `test_query_returns_false_within_pool_timeout_when_pool_is_exhausted`: with `pool_timeout` removed the call waits
  SQLAlchemy's default 30 s, so the bound fails (the test then takes 30 s). With `sqlalchemy.exc.TimeoutError` not
  caught, it raises.
- `test_probe_raises_error_from_worker[TimeoutError]`: today the probe returns `False`.

All of the above were run in a scratch copy of `ad8659d` while writing this plan, with the results stated.

Not tested by an automated test:

- DW1, "the next migration does not break it": no migration is added here. The test no longer names a revision,
  which a reader checks in the diff.
- DW3, a type error in `e2e/` fails `make check-e2e`: a check, not a test. Tried by hand: a `string` assigned to a
  `number` in a spec file gives `TS2322` and exit code 2.
- DW9, `StallingProxy.stall` cancels an earlier timer: no timer exists after this change (question 1).
- DW9, a failing deadline test still gets its engine disposed: it needs a failing test. The fixture's `dispose()`
  is unconditional, which a reader checks in the diff.
- DW11: when the collector runs cannot be forced from a test of the real suite; the fixture's `gc.collect()` turns
  a leak into a failure of the test that made it.
- A worker that raises after the deadline: the future is abandoned; no test waits for it.

## Checks

On every commit, the fast checks of its layer:

- database and backend engineers: `make check-backend`
- frontend engineer: `make check-frontend`

On each engineer's last commit: `make check-database` (database, backend) and `make check-e2e` (frontend). Once on
the top commit: `make check`, with `make api` and `make web` stopped.

`make check-backend` gains the three template tests and the worker-error test; `make check-database` loses 6 s of
sleeping and gains two tests; `make check-e2e` gains `tsc`.

Versions checked on 2026-12-10, each the current stable release unless noted:

| Tool | Version | Source |
| --- | --- | --- |
| TypeScript | 6.0.3 in both packages; latest is 7.0.2, not usable yet (see "Options not taken") | npm registry |
| typescript-eslint | 8.75.0, peer `typescript >=4.8.4 <6.1.0` | npm registry |
| Vite, Vitest | 8.4.2, 5.1.2 | npm registry |
| @playwright/test | 1.65.2 | npm registry |
| @types/node | 26.6.12 | npm registry |
| Alembic | 1.20.1; the `module` hook runner exists since 1.16.3, no deprecation on `post_write_hooks` | PyPI, Alembic documentation, "Auto Generating Migrations" |
| SQLAlchemy, psycopg | 2.1.10, 3.3.10 | PyPI |
| pytest, ruff, mypy | 9.2.0, 0.17.7, 2.4.1 | PyPI |
| PostgreSQL | 17 (`pg_terminate_backend(pid, timeout)` exists since 14) | `compose.yaml` |

No dependency is added to the backend or the frontend. `e2e/` gains `@types/node`, which its type check needs.

## Questions

1. **`StallingProxy`: cancel the earlier timer, or have no timer?** The issue says "`StallingProxy.stall` cancels an
   earlier timer".
   - (a) Keep `stall(seconds)` and cancel the earlier timer, as written. It needs an observable state and a test of
     two stalls in a row; the stall test keeps its 6 s sleep.
   - (b) Replace it by the `stalled()` context manager: no timer to cancel, the stall ends with the block, the
     database tests run 6 s faster. The line of the issue is met by removal, not by a test.
   - Recommended, and what the plan describes: (b).
2. **Format new revisions with ruff?** The issue asks that a new revision passes `ruff check`. With the imports
   removed it does, but it still fails `ruff format --check`, which `make check-backend` runs (single quotes from
   `repr()`, a trailing space after an empty "Revises:"), so the first real migration would fail the check as
   generated.
   - (a) Add the `[post_write_hooks]` ruff hook and test `ruff format --check` too (five lines in `alembic.ini`).
   - (b) Only what the issue names; the author of each migration runs `ruff format` by hand.
   - Recommended, and what the plan describes: (a).
