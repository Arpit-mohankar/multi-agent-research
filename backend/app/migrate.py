"""Bring the database up to this version: uv run python -m app.migrate

Each deploy runs this before the new version starts, while the old one still works. After going
back to an older version the database is newer than the code. That is fine, because changes only add
things.
"""

from pathlib import Path

import sqlalchemy
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from app.config import Settings


def migrate(config: Config, database_url: str) -> str:
    config.attributes["database_url"] = database_url
    known = {script.revision for script in ScriptDirectory.from_config(config).walk_revisions()}
    engine = sqlalchemy.create_engine(database_url)
    with engine.connect() as connection:
        current = MigrationContext.configure(connection).get_current_revision()
    engine.dispose()
    if current and current not in known:
        return f"The database is newer than this version ({current}), so nothing was changed."
    command.upgrade(config, "head")
    return "The database is up to date."


if __name__ == "__main__":
    print(migrate(Config(Path(__file__).parents[1] / "alembic.ini"), Settings().database_url))
