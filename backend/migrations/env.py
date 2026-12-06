from __future__ import annotations

import os

from alembic import context
from sqlalchemy import create_engine

from iip.config import Settings


def run_migrations_online() -> None:
    url = os.environ.get("IIP_MIGRATION_URL") or Settings().database_url
    engine = create_engine(url)
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=None)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
