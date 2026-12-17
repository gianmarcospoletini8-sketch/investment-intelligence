from dataclasses import replace
from datetime import date

from iip.engines.first_run import SetupFacts, steps, summary

TODAY = date(2026, 12, 17)
EMPTY = SetupFacts(
    today=TODAY,
    sec_user_agent=False,
    tiingo=False,
    eodhd=False,
    fred=False,
    finnhub=False,
    telegram=False,
    ai_key=False,
    ai_key_expires=False,
    backup_copy=False,
    last_prices_ok=None,
    instruments=0,
    profile=False,
)


def by_key(f: SetupFacts) -> dict[str, dict]:
    return {s["chiave"]: s for s in steps(f)}


def test_empty_setup() -> None:
    items = steps(EMPTY)
    s = summary(items)
    assert not s["pronto"] and s["mancano_obbligatori"] == ["sec", "watchlist", "primi_dati"]
    k = by_key(EMPTY)
    assert "run-jobs" in k["primi_dati"]["come"]
    assert k["ai_scadenza"]["fatto"]  # senza chiave non serve la scadenza
    assert all(st["come"] for st in items if not st["fatto"])


def test_ready_and_stale() -> None:
    f = replace(EMPTY, sec_user_agent=True, instruments=3, last_prices_ok=date(2026, 12, 16))
    assert summary(steps(f))["pronto"]
    assert by_key(f)["primi_dati"]["come"] is None
    stale = replace(f, last_prices_ok=date(2026, 12, 10))
    k = by_key(stale)
    assert not k["primi_dati"]["fatto"] and "2026-12-10" in k["primi_dati"]["come"]


def test_ai_expiry_step() -> None:
    k = by_key(replace(EMPTY, ai_key=True))
    assert not k["ai_scadenza"]["fatto"] and "IIP_AI_KEY_EXPIRES" in k["ai_scadenza"]["come"]
    assert by_key(replace(EMPTY, ai_key=True, ai_key_expires=True))["ai_scadenza"]["fatto"]
