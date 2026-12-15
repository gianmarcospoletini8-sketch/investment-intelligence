"""Piano per i crolli (ADR 0050)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from iip.analysis import crash_plan
from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.engines.alerts.rules import AlertKind, crash_alert

WL = Watchlist(instruments=[WatchedInstrument(id="VWRL", currency="EUR", sources={"x": "V"})])
NOW = datetime(2026, 12, 15, tzinfo=UTC)


def test_crash_alert_text_and_refs() -> None:
    a = crash_alert("VWRL", 0.2, -0.234, date(2026, 2, 3), "compro 2.000 euro di VWRL")
    assert a.kind is AlertKind.CRASH and a.ref == "crollo:VWRL:20:2026-02-03"
    assert "-23%" in a.text and "-20%" in a.text and "compro 2.000" in a.text


def test_plan_roundtrip_and_alerts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    wl_path = tmp_path / "watchlist.json"
    assert crash_plan.load_plan(wl_path).steps == []
    plan = crash_plan.CrashPlan(
        steps=[
            crash_plan.CrashStep(drop=0.3, plan="raddoppio il PAC"),
            crash_plan.CrashStep(drop=0.2, plan="non vendo niente"),
        ]
    )
    crash_plan.save_plan(wl_path, plan)
    assert crash_plan.load_plan(wl_path).steps[0].plan == "raddoppio il PAC"

    def fake(repo: object, wl: object, index: str, as_of: object) -> dict[str, object]:
        return {"indice": index, "massimo": "2026-02-03", "ultimo": "2026-12-14", "calo": -0.25}

    monkeypatch.setattr(crash_plan, "drawdown", fake)
    alerts = crash_plan.crash_alerts(None, WL, wl_path, NOW)  # type: ignore[arg-type]
    assert [a.data["soglia"] for a in alerts] == [0.2]
    view = crash_plan.plan_view(None, WL, wl_path, NOW)  # type: ignore[arg-type]
    assert view["scattati"] == [0.2] and view["stato"]["calo"] == -0.25
