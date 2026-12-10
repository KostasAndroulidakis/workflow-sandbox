from pathlib import Path

import pytest
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from reading_list.database import application_engine

ALEMBIC_CONFIG_PATH = Path(__file__).resolve().parents[1] / "alembic.ini"
FIRST_REVISION = "0001"


@pytest.mark.database
def test_database_is_at_head_revision() -> None:
    head_revision = ScriptDirectory.from_config(Config(ALEMBIC_CONFIG_PATH)).get_current_head()

    with application_engine().connect() as connection:
        stored_revision = MigrationContext.configure(connection).get_current_revision()

    assert head_revision == FIRST_REVISION
    assert stored_revision == head_revision
