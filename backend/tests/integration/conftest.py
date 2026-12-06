"""Fixture condivise dei test sul database reale."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from iip.dal.adapters import sec_edgar, tiingo
from iip.db.repository import Repository

URL = os.environ.get("IIP_TEST_DATABASE_URL")
BACKEND = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    if not URL:
        pytest.skip("IIP_TEST_DATABASE_URL non impostata")
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    os.environ["IIP_MIGRATION_URL"] = URL
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    eng = create_engine(URL)
    yield eng
    eng.dispose()
    command.downgrade(cfg, "base")


@pytest.fixture
def repo(engine: Engine) -> Iterator[Repository]:
    with Session(engine) as s:
        r = Repository(s)
        r.upsert_source(sec_edgar.INFO)
        r.upsert_source(tiingo.INFO)
        yield r
        s.rollback()
