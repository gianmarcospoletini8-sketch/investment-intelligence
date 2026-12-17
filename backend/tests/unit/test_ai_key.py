"""Avviso scadenza della chiave AI (ADR 0087)."""

from __future__ import annotations

from datetime import UTC, date, datetime

from iip.analysis.ai_usage import key_alerts, key_days_left
from iip.config import Settings
from iip.engines.alerts.rules import ai_key_alert, ai_key_step

EXP = date(2027, 1, 8)


def test_steps() -> None:
    assert ai_key_step(45) is None and ai_key_step(30) == 30 and ai_key_step(20) == 30
    assert ai_key_step(14) == 14 and ai_key_step(5) == 7 and ai_key_step(2) == 3
    assert ai_key_step(1) == 1 and ai_key_step(0) == 0 and ai_key_step(-4) == 0
    a = ai_key_alert(EXP, 22)
    assert a is not None and a.key == "chiave_ai:2027-01-08:30" and "22 giorni" in a.text
    assert "scaduta" in (ai_key_alert(EXP, -1) or a).text and ai_key_alert(EXP, 60) is None


def test_settings() -> None:
    now = datetime(2026, 12, 17, 22, tzinfo=UTC)  # 23:00 a Roma, 17 dicembre
    s = Settings(anthropic_api_key="x", ai_key_expires=EXP)
    assert key_days_left(s, now) == 22
    (a,) = key_alerts(s, now)
    assert a.data["giorni"] == 22
    assert key_alerts(Settings(anthropic_api_key="x"), now) == []
    assert key_days_left(Settings(ai_key_expires=EXP), now) is None  # nessuna chiave
    assert Settings.model_validate({"ai_key_expires": "2027-01-08"}).ai_key_expires == EXP
