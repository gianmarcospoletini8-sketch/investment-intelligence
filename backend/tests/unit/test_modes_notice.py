"""Promemoria automatici delle modalita' guidate (ADR 0092)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from iip.analysis import modes_notice
from iip.engines.modes.notice import (
    format_monthly,
    format_promotion,
    last_deadline,
    masters_due,
    monthly_due,
    pagella_from_arena,
    promotion_change,
)
from iip.engines.modes.profile import Mode

PLAN: dict[str, Any] = {
    "mese": "2027-01",
    "nome": "Nucleo + satellite",
    "piano": {
        "versamento_eur": 500.0,
        "totale_dopo_eur": 10500.0,
        "ordini": [
            {
                "azione": "compra",
                "importo_eur": 375.0,
                "nome": "Vanguard FTSE All-World",
                "codice": "VWCE",
                "imposta_stimata_eur": None,
            },
            {
                "azione": "vendi",
                "importo_eur": 1200.0,
                "nome": "Apple",
                "codice": None,
                "imposta_stimata_eur": 80.0,
            },
        ],
        "avvisi": ["satellite vecchio"],
    },
}


def test_monthly_due_once_per_month() -> None:
    assert monthly_due(date(2027, 1, 1), None)
    assert monthly_due(date(2027, 2, 1), "2027-01")
    assert not monthly_due(date(2027, 1, 20), "2027-01")


def test_promotion_change_kinds() -> None:
    assert promotion_change(None, "maestri", first=True) is None
    assert promotion_change("a", "a", first=False) is None
    assert promotion_change(None, "a", first=False) == "promossa"
    assert promotion_change("a", None, first=False) == "retrocessa"
    assert promotion_change("a", "b", first=False) == "sostituita"
    text = format_promotion("retrocessa", "a", None, {"a": "Strategia A"})
    assert "Strategia A" in text and "ETF mondiale" in text


def test_masters_deadlines() -> None:
    assert last_deadline(date(2027, 1, 10)) == date(2026, 11, 16)
    assert last_deadline(date(2027, 2, 16)) == date(2027, 2, 16)
    assert masters_due(date(2027, 2, 16), date(2027, 1, 5))
    assert not masters_due(date(2027, 2, 15), date(2027, 1, 5))
    assert not masters_due(date(2027, 2, 20), date(2027, 2, 17))
    assert not masters_due(date(2027, 2, 20), None)  # il primo scarico si lancia a mano


def test_format_monthly_lists_orders_and_pagella() -> None:
    pag = {
        "periodo": "dal 2016-12 al 2026-11",
        "righe": [{"nome": "Modalita' Pilota", "rendimento_annuo": 0.091}],
        "battuti": 6,
        "su": 7,
    }
    text = format_monthly(PLAN, pag)
    assert "compra 375 EUR di Vanguard FTSE All-World (VWCE)" in text
    assert "vendi 1.200 EUR di Apple, imposta stimata 80 EUR" in text
    assert "+9,1% l'anno" in text
    assert "6 fondi professionali su 7" in text
    assert "Attenzione: satellite vecchio" in text


def test_pagella_from_arena() -> None:
    arena = {
        "dal": "2016-12-30",
        "al": "2026-11-30",
        "riferimento": "VWRL",
        "righe": [
            {"key": "modo_pilota", "nome": "Pilota", "gruppo": "modalita", "rendimento_annuo": 0.1},
            {"key": "VWRL", "nome": "Mondo", "gruppo": "indice", "rendimento_annuo": 0.11},
            {"key": "F1", "nome": "F1", "gruppo": "professionista", "rendimento_annuo": 0.08},
            {"key": "F2", "nome": "F2", "gruppo": "professionista", "rendimento_annuo": 0.12},
        ],
        "professionisti_battuti": {"modo_pilota": {"battuti": 1, "su": 2}},
    }
    p = pagella_from_arena(arena, "modo_pilota")
    assert p is not None
    assert [r["nome"] for r in p["righe"]] == ["Pilota", "Mondo", "F2"]
    assert (p["battuti"], p["su"]) == (1, 2)
    assert pagella_from_arena(arena, "modo_nucleo") is None
    assert pagella_from_arena(arena, None) is None


class FakeRepo:
    def __init__(self) -> None:
        self.runs: list[SimpleNamespace] = []

    def calc_runs(self, limit: int = 50, model_name: str | None = None) -> list[Any]:
        rows = [r for r in self.runs if model_name in (None, r.model_name)]
        return list(reversed(rows))[:limit]

    def save_calc_run(self, model, version, params, inputs, output, started, finished) -> int:  # type: ignore[no-untyped-def]
        self.runs.append(SimpleNamespace(model_name=model, output=output))
        return len(self.runs)


@pytest.fixture
def patched(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {"scelta": None, "saved": SimpleNamespace(modalita=Mode.PILOTA)}
    monkeypatch.setattr(
        modes_notice.modes_analysis,
        "promotion",
        lambda repo: SimpleNamespace(scelta=state["scelta"]),
    )
    monkeypatch.setattr(modes_notice.modes_analysis, "load_saved", lambda d: state["saved"])
    monkeypatch.setattr(modes_notice.modes_analysis, "plan", lambda *a: PLAN)
    monkeypatch.setattr(modes_notice, "_pagella", lambda *a: None)
    return state


def _run(repo: FakeRepo, when: datetime, out: list[str], fail: bool = False) -> dict[str, Any]:
    def send(text: str) -> None:
        if fail:
            raise RuntimeError("rete giu'")
        out.append(text)

    return modes_notice.run_notices(
        repo,  # type: ignore[arg-type]
        None,  # type: ignore[arg-type]
        Path("."),
        lambda: when,
        send,
    )


def test_run_notices_monthly_once_and_promotion(patched: dict[str, Any]) -> None:
    repo, sent = FakeRepo(), []
    r = _run(repo, datetime(2027, 1, 2, 22, tzinfo=UTC), sent)
    assert r["inviati"] == ["mese"] and len(repo.runs) == 1
    r = _run(repo, datetime(2027, 1, 3, 22, tzinfo=UTC), sent)
    assert r["inviati"] == [] and len(repo.runs) == 1  # niente da registrare
    patched["scelta"] = "maestri"
    r = _run(repo, datetime(2027, 1, 4, 22, tzinfo=UTC), sent)
    assert r["inviati"] == ["cambio_satellite"]
    assert "Copia i maestri" in sent[-1]
    assert repo.runs[-1].output == {
        "scelta": "maestri",
        "mese_inviato": "2027-01",
        "inviati": ["cambio_satellite"],
    }
    r = _run(repo, datetime(2027, 2, 1, 8, tzinfo=UTC), sent)
    assert r["inviati"] == ["mese"]


def test_run_notices_retries_after_failed_send(patched: dict[str, Any]) -> None:
    repo, sent = FakeRepo(), []
    _run(repo, datetime(2027, 1, 2, tzinfo=UTC), sent)
    patched["scelta"] = "maestri"
    r = _run(repo, datetime(2027, 1, 3, tzinfo=UTC), sent, fail=True)
    assert r["errori"] and repo.runs[-1].output["scelta"] is None
    r = _run(repo, datetime(2027, 1, 4, tzinfo=UTC), sent)
    assert r["inviati"] == ["cambio_satellite"]


def test_run_notices_without_telegram_or_profile(patched: dict[str, Any]) -> None:
    repo = FakeRepo()
    r = modes_notice.run_notices(
        repo,  # type: ignore[arg-type]
        None,  # type: ignore[arg-type]
        Path("."),
        lambda: datetime(2027, 1, 2, tzinfo=UTC),
        None,
    )
    assert r["inviati"] == [] and not repo.runs
    patched["saved"] = None
    r = _run(repo, datetime(2027, 1, 2, tzinfo=UTC), [])
    assert r["inviati"] == [] and "nessuna modalita'" in r["nota"]
