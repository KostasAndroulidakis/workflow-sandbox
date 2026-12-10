import threading
from concurrent.futures import Future, wait
from functools import cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from reading_list.settings import database_url

DATABASE_TIMEOUT_SECONDS = 2
POOL_SIZE = 5
POOL_MAX_OVERFLOW = 5


def create_database_engine(url: str) -> Engine:
    # pool_pre_ping: a database restart leaves dead connections in the pool; the health probe must not report them.
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=POOL_SIZE,
        max_overflow=POOL_MAX_OVERFLOW,
        pool_timeout=DATABASE_TIMEOUT_SECONDS,
        connect_args={"connect_timeout": DATABASE_TIMEOUT_SECONDS},
    )


@cache
def application_engine() -> Engine:
    return create_database_engine(database_url())


def answers_select_one(engine: Engine) -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except OperationalError, PoolTimeoutError:
        return False
    return True


def _report_outcome(engine: Engine, outcome: Future[bool]) -> None:
    try:
        outcome.set_result(answers_select_one(engine))
    except Exception as error:  # noqa: BLE001 - handed to the caller through the future
        outcome.set_exception(error)


def is_database_reachable(engine: Engine) -> bool:
    # A pooled connection that stops answering has no time limit of its own, so the caller waits on a deadline.
    # A daemon thread, not a ThreadPoolExecutor: its workers are joined at exit, and a stalled one would hang shutdown.
    # A late result or error stays in the abandoned future and is never raised.
    # The deadline is "no outcome yet", not a caught TimeoutError: the worker may raise one of its own.
    outcome: Future[bool] = Future()
    threading.Thread(target=_report_outcome, args=(engine, outcome), daemon=True).start()
    if not wait([outcome], timeout=DATABASE_TIMEOUT_SECONDS).done:
        return False
    return outcome.result()
