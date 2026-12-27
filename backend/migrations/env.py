from alembic import context
from sqlalchemy import create_engine
from sqlmodel import SQLModel

from app import tables  # noqa: F401  (registers the tables)
from app.config import Settings

url = context.config.attributes.get("database_url") or Settings().database_url
with create_engine(url).connect() as connection:
    context.configure(connection=connection, target_metadata=SQLModel.metadata)
    with context.begin_transaction():
        context.run_migrations()
