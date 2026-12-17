"""Guida al primo avvio (ADR 0099): legge impostazioni, ultimo aggiornamento dei prezzi e
profilo, e chiede al motore quali passi mancano."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import func, select

from iip.analysis.modes import PROFILE_FILE
from iip.config import Settings
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.db.schema import JobRunRow
from iip.engines import first_run


def facts(repo: Repository, wl: Watchlist, settings: Settings, today: date) -> first_run.SetupFacts:
    q = select(func.max(JobRunRow.run_date)).where(
        JobRunRow.job == "prices", JobRunRow.status == "ok"
    )
    last_ok = repo.s.execute(q).scalar_one_or_none()
    # Nel contenitore dell'API la copia dei backup e' nota solo con il nome del file .env.
    copy = settings.backup_copy_dir or os.environ.get("IIP_BACKUP_COPIA", "")
    return first_run.SetupFacts(
        today=today,
        sec_user_agent="@" in settings.sec_user_agent,
        tiingo=bool(settings.tiingo_token),
        eodhd=bool(settings.eodhd_api_key),
        fred=bool(settings.fred_api_key),
        finnhub=bool(settings.finnhub_api_key),
        telegram=bool(settings.telegram_bot_token and settings.telegram_chat_id),
        ai_key=bool(settings.anthropic_api_key),
        ai_key_expires=settings.ai_key_expires is not None,
        backup_copy=bool(copy.strip()),
        last_prices_ok=last_ok,
        instruments=len(wl.instruments),
        profile=(Path(settings.watchlist_path).parent / PROFILE_FILE).exists(),
    )


def view(repo: Repository, wl: Watchlist, settings: Settings, today: date) -> dict[str, Any]:
    items = first_run.steps(facts(repo, wl, settings, today))
    return {"passi": items, **first_run.summary(items)}
