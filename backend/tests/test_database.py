import gc
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager

import pytest
from sqlalchemy import Engine, QueuePool, event, text
from stalling_proxy import StallingProxy

from reading_list.database import (
    DATABASE_TIMEOUT_SECONDS,
    POOL_MAX_OVERFLOW,
    POOL_SIZE,
    answers_select_one,
    application_engine,
    create_database_engine,
    is_database_reachable,
)
from reading_list.settings import database_url

NOTHING_LISTENS_URL = "postgresql+psycopg://user:password@127.0.0.1:1/database"
TIMING_MARGIN_SECONDS = 1
DEADLINE_WITH_MARGIN_SECONDS = DATABASE_TIMEOUT_SECONDS + TIMING_MARGIN_SECONDS
IDLE_POLL_SECONDS = 0.05
MILLISECONDS_PER_SECOND = 1000
WORKER_ERROR_MESSAGE = "raised inside the probe worker"


@pytest.fixture
def stalling_proxy() -> Iterator[StallingProxy]:
    proxy = StallingProxy(database_url())
    yield proxy
    proxy.close()


def assert_returns_false_in_time(call: Callable[[], bool]) -> None:
    started = time.monotonic()
    answer = call()
    elapsed = time.monotonic() - started

    assert answer is False
    assert elapsed < DEADLINE_WITH_MARGIN_SECONDS


@contextmanager
def every_connection_held(engine: Engine) -> Iterator[None]:
    with ExitStack() as held_connections:
        for _ in range(POOL_SIZE + POOL_MAX_OVERFLOW):
            held_connections.enter_context(engine.connect())
        yield


def wait_until_idle(engine: Engine, give_up_at: float) -> bool:
    pool = engine.pool
    assert isinstance(pool, QueuePool)
    while pool.checkedout() > 0:
        if time.monotonic() >= give_up_at:
            return False
        time.sleep(IDLE_POLL_SECONDS)
    return True


@pytest.fixture
def make_engine() -> Iterator[Callable[[str], Engine]]:
    engines: list[Engine] = []

    def make(url: str) -> Engine:
        engine = create_database_engine(url)
        engines.append(engine)
        return engine

    yield make
    # A probe that missed its deadline may still hold a connection; dispose closes only the ones in the pool.
    give_up_at = time.monotonic() + DEADLINE_WITH_MARGIN_SECONDS
    idle = [wait_until_idle(engine, give_up_at) for engine in engines]
    for engine in engines:
        engine.dispose()
    # psycopg warns when it collects an open connection; collecting here makes a leak fail this test, not a later one.
    gc.collect()
    assert all(idle), "a probe worker still holds a connection"


def test_probe_returns_false_when_nothing_listens(make_engine: Callable[[str], Engine]) -> None:
    engine = make_engine(NOTHING_LISTENS_URL)

    assert is_database_reachable(engine) is False


@pytest.mark.parametrize("error_type", [TimeoutError, RuntimeError])
def test_probe_raises_error_from_worker(make_engine: Callable[[str], Engine], error_type: type[Exception]) -> None:
    engine = make_engine(NOTHING_LISTENS_URL)

    def raise_error(*connect_arguments: object) -> None:
        raise error_type(WORKER_ERROR_MESSAGE)

    event.listen(engine, "do_connect", raise_error)

    with pytest.raises(error_type, match=WORKER_ERROR_MESSAGE):
        is_database_reachable(engine)


@pytest.mark.database
def test_probe_returns_true_against_running_database() -> None:
    assert is_database_reachable(application_engine()) is True


@pytest.mark.database
def test_probe_returns_true_after_pooled_connection_was_ended(make_engine: Callable[[str], Engine]) -> None:
    engine = make_engine(database_url())
    with engine.connect() as connection:
        backend_pid = connection.execute(text("SELECT pg_backend_pid()")).scalar_one()

    with make_engine(database_url()).connect() as connection:
        ended = connection.execute(
            text("SELECT pg_terminate_backend(:pid, :timeout_milliseconds)"),
            {"pid": backend_pid, "timeout_milliseconds": DATABASE_TIMEOUT_SECONDS * MILLISECONDS_PER_SECOND},
        ).scalar_one()
    assert ended is True

    assert is_database_reachable(engine) is True


@pytest.mark.database
def test_probe_returns_false_within_deadline_when_pooled_connection_stops_answering(
    stalling_proxy: StallingProxy, make_engine: Callable[[str], Engine]
) -> None:
    engine = make_engine(stalling_proxy.url)
    assert is_database_reachable(engine) is True

    with stalling_proxy.stalled():
        assert_returns_false_in_time(lambda: is_database_reachable(engine))

    assert is_database_reachable(engine) is True


@pytest.mark.database
def test_probe_returns_false_within_deadline_when_pool_is_exhausted(make_engine: Callable[[str], Engine]) -> None:
    engine = make_engine(database_url())
    with every_connection_held(engine):
        assert_returns_false_in_time(lambda: is_database_reachable(engine))

    assert is_database_reachable(engine) is True


@pytest.mark.database
def test_query_returns_false_within_pool_timeout_when_pool_is_exhausted(make_engine: Callable[[str], Engine]) -> None:
    engine = make_engine(database_url())
    with every_connection_held(engine):
        assert_returns_false_in_time(lambda: answers_select_one(engine))
