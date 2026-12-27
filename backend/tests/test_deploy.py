"""What a deploy relies on: database changes that survive going back, and readable logs."""

import json
import logging
import shutil

import psycopg
import pytest
from alembic.config import Config
from conftest import SERVER

from app.logs import JsonLines
from app.migrate import migrate

NAME = "research_migrate_test"
URL = f"postgresql+psycopg://{SERVER}/{NAME}"


@pytest.fixture
def new_database():
    with psycopg.connect(f"postgresql://{SERVER}/postgres", autocommit=True) as server:
        server.execute(f"drop database if exists {NAME} with (force)")
        server.execute(f"create database {NAME}")
        yield
        server.execute(f"drop database {NAME} with (force)")


def revision() -> str:
    with psycopg.connect(f"postgresql://{SERVER}/{NAME}") as connection:
        return connection.execute("select version_num from alembic_version").fetchone()[0]


def test_an_older_version_starts_on_a_newer_database(new_database, alembic_config, tmp_path):
    assert migrate(Config(alembic_config.config_file_name), URL) == "The database is up to date."
    newest = revision()

    folder = shutil.copytree(alembic_config.get_main_option("script_location"), tmp_path / "old")
    [script] = (folder / "versions").glob(f"{newest}_*.py")
    script.unlink()
    older = Config(alembic_config.config_file_name)
    older.set_main_option("script_location", str(folder))
    assert "newer than this version" in migrate(older, URL)
    assert revision() == newest


def test_logs_are_one_json_object_a_line():
    try:
        raise ValueError("first line\nsecond line")
    except ValueError as error:
        record = logging.LogRecord(
            "app", logging.ERROR, "f", 1, "Failed: %s", ("x",), (ValueError, error, None)
        )
    record.id = 7
    line = JsonLines().format(record)
    assert "\n" not in line
    saved = json.loads(line)
    assert (saved["level"], saved["message"], saved["id"]) == ("error", "Failed: x", 7)
    assert "second line" in saved["error"]
