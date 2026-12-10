import time

import pytest
from conftest import StallingProxy
from sqlalchemy import Engine, QueuePool

from reading_list.database import (
    DATABASE_TIMEOUT_SECONDS,
    POOL_MAX_OVERFLOW,
    POOL_SIZE,
    application_engine,
    create_database_engine,
    is_database_reachable,
)
from reading_list.settings import database_url

NOTHING_LISTENS_URL = "postgresql+psycopg://user:password@127.0.0.1:1/database"
TIMING_MARGIN_SECONDS = 1
STALL_LENGTH_IN_TIMEOUTS = 3
IDLE_POLL_SECONDS = 0.05


def assert_probe_returns_false_within_deadline(engine: Engine) -> None:
    started = time.monotonic()
    reachable = is_database_reachable(engine)
    elapsed = time.monotonic() - started

    assert reachable is False
    assert elapsed < DATABASE_TIMEOUT_SECONDS + TIMING_MARGIN_SECONDS


def dispose_when_idle(engine: Engine) -> None:
    # A probe that missed its deadline may still hold a connection; dispose closes only the ones in the pool.
    pool = engine.pool
    assert isinstance(pool, QueuePool)
    give_up_at = time.monotonic() + DATABASE_TIMEOUT_SECONDS + TIMING_MARGIN_SECONDS
    while pool.checkedout() > 0:
        assert time.monotonic() < give_up_at, "a probe worker still holds a connection"
        time.sleep(IDLE_POLL_SECONDS)
    engine.dispose()


def test_probe_returns_false_when_nothing_listens() -> None:
    engine = create_database_engine(NOTHING_LISTENS_URL)

    assert is_database_reachable(engine) is False


def test_engine_checks_pooled_connections_before_use() -> None:
    engine = create_database_engine(NOTHING_LISTENS_URL)

    assert engine.pool._pre_ping is True


@pytest.mark.database
def test_probe_returns_true_against_running_database() -> None:
    assert is_database_reachable(application_engine()) is True


@pytest.mark.database
def test_probe_returns_false_within_deadline_when_pooled_connection_stops_answering(
    stalling_proxy: StallingProxy,
) -> None:
    engine = create_database_engine(stalling_proxy.url)
    try:
        assert is_database_reachable(engine) is True

        stall_seconds = STALL_LENGTH_IN_TIMEOUTS * DATABASE_TIMEOUT_SECONDS
        stall_end = time.monotonic() + stall_seconds
        stalling_proxy.stall(stall_seconds)
        assert_probe_returns_false_within_deadline(engine)

        time.sleep(max(0.0, stall_end - time.monotonic()))
        assert is_database_reachable(engine) is True
    finally:
        dispose_when_idle(engine)


@pytest.mark.database
def test_probe_returns_false_within_deadline_when_pool_is_exhausted() -> None:
    engine = create_database_engine(database_url())
    held_connections = [engine.connect() for _ in range(POOL_SIZE + POOL_MAX_OVERFLOW)]
    try:
        assert_probe_returns_false_within_deadline(engine)
    finally:
        for connection in held_connections:
            connection.close()
    try:
        assert is_database_reachable(engine) is True
    finally:
        dispose_when_idle(engine)
