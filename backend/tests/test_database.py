from reading_list.database import create_database_engine, is_database_reachable

NOTHING_LISTENS_URL = "postgresql+psycopg://user:password@127.0.0.1:1/database"


def test_probe_returns_false_when_nothing_listens() -> None:
    engine = create_database_engine(NOTHING_LISTENS_URL)

    assert is_database_reachable(engine) is False


def test_engine_checks_pooled_connections_before_use() -> None:
    engine = create_database_engine(NOTHING_LISTENS_URL)

    assert engine.pool._pre_ping is True
