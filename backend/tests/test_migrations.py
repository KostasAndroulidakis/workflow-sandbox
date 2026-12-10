import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from reading_list.database import application_engine

BACKEND_PATH = Path(__file__).resolve().parents[1]
ALEMBIC_CONFIG_PATH = BACKEND_PATH / "alembic.ini"
PYPROJECT_PATH = BACKEND_PATH / "pyproject.toml"


@pytest.mark.database
def test_database_is_at_head_revision() -> None:
    head_revision = ScriptDirectory.from_config(Config(ALEMBIC_CONFIG_PATH)).get_current_head()

    with application_engine().connect() as connection:
        stored_revision = MigrationContext.configure(connection).get_current_revision()

    assert head_revision is not None
    assert stored_revision == head_revision


@pytest.fixture
def generated_script_directory(tmp_path: Path) -> ScriptDirectory:
    # Two heads, so that the third revision is a merge and its down_revision a tuple.
    config = Config(ALEMBIC_CONFIG_PATH)
    shutil.copy(Path(ScriptDirectory.from_config(config).dir) / "script.py.mako", tmp_path)
    (tmp_path / "versions").mkdir()
    config.set_main_option("script_location", str(tmp_path))
    # Outside backend/, ruff takes its settings from the working directory, so the hook must run from backend/.
    config.set_section_option("post_write_hooks", "ruff.cwd", str(BACKEND_PATH))
    command.revision(config, message="first")
    command.revision(config, message="second", head="base")
    command.merge(config, "heads", message="merge")
    return ScriptDirectory.from_config(config)


def assert_backend_tool_passes(*arguments: str) -> None:
    result = subprocess.run(
        [sys.executable, "-m", *arguments], cwd=BACKEND_PATH, capture_output=True, text=True, check=False
    )

    assert result.returncode == 0, result.stdout + result.stderr


def test_new_revisions_pass_ruff_check(generated_script_directory: ScriptDirectory) -> None:
    assert_backend_tool_passes("ruff", "check", "--config", str(PYPROJECT_PATH), generated_script_directory.versions)


def test_new_revisions_pass_ruff_format_check(generated_script_directory: ScriptDirectory) -> None:
    assert_backend_tool_passes(
        "ruff", "format", "--check", "--config", str(PYPROJECT_PATH), generated_script_directory.versions
    )


def test_merge_revision_passes_mypy(generated_script_directory: ScriptDirectory) -> None:
    merge_revision = generated_script_directory.get_revision("head")
    assert merge_revision is not None
    assert isinstance(merge_revision.down_revision, tuple)
    assert set(merge_revision.down_revision) == set(generated_script_directory.get_bases())

    # The generated modules are thrown away, so they stay out of the project's mypy cache.
    assert_backend_tool_passes(
        "mypy", "--config-file", str(PYPROJECT_PATH), "--cache-dir", "/dev/null", generated_script_directory.versions
    )
