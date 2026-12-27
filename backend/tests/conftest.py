"""Tests never send traces, whatever the developer has set."""

import os

os.environ["LANGSMITH_TRACING"] = "false"

from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config

SERVER = os.environ.get("TEST_DATABASE_SERVER", "research:research@127.0.0.1:5433")
NAME = "research_test"


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    config = Config(Path(__file__).parents[1] / "alembic.ini")
    config.attributes["database_url"] = f"postgresql+psycopg://{SERVER}/{NAME}"
    return config


@pytest.fixture(scope="session")
def empty_database(alembic_config: Config) -> str:
    """A database only for tests, made with the real migrations."""
    try:
        with psycopg.connect(f"postgresql://{SERVER}/postgres", autocommit=True) as server:
            server.execute(f"drop database if exists {NAME} with (force)")
            server.execute(f"create database {NAME}")
    except psycopg.OperationalError as error:
        pytest.fail(f"Start the database: docker compose -f docker-compose.dev.yml up -d\n{error}")
    command.upgrade(alembic_config, "head")
    return alembic_config.attributes["database_url"]


@pytest.fixture
def database_url(empty_database: str) -> str:
    with psycopg.connect(f"postgresql://{SERVER}/{NAME}", autocommit=True) as connection:
        connection.execute("truncate users, questions, follow_ups, steps restart identity")
    return empty_database
