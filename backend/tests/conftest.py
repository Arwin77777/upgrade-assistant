"""Shared test setup. Tests use a real Postgres, in a database of their own."""

import os
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg.conninfo import conninfo_to_dict

# The defaults match .env.example. The name must end in _test, because the
# database is deleted before and after the tests.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql://upgrade:localdevonly@127.0.0.1:5432/upgrade_assistant_test",
)
ALEMBIC_INI = Path(__file__).parent.parent / "alembic.ini"


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """Create an empty database once, and build the tables with the real migrations."""
    name = conninfo_to_dict(TEST_DATABASE_URL)["dbname"]
    assert name.endswith("_test"), "Refusing to delete a database not named *_test"

    with psycopg.connect(TEST_DATABASE_URL, dbname="postgres", autocommit=True) as admin:
        admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        admin.execute(f'CREATE DATABASE "{name}"')
        try:
            with pytest.MonkeyPatch.context() as patch:
                patch.setenv("DATABASE_URL", TEST_DATABASE_URL)
                command.upgrade(Config(ALEMBIC_INI), "head")
            yield TEST_DATABASE_URL
        finally:
            admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')


@pytest.fixture
def connection(database_url: str) -> Iterator[psycopg.Connection]:
    """A connection that undoes everything after each test."""
    with psycopg.connect(database_url) as connection:
        yield connection
        connection.rollback()
