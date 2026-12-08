"""Controllo di salute e invio del messaggio (ADR 0020)."""

from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any

import httpx
import pytest

from iip.config import Settings
from iip.dal import notify
from iip.jobs import health_check
from iip.jobs.health import (
    HealthReport,
    JobState,
    check_health,
    format_message,
    previous_business_day,
)
from iip.jobs.scheduler import ROME

TUE = date(2026, 12, 8)  # martedi'
MON = date(2026, 12, 7)
AT = datetime(2026, 12, 8, 23, 5, tzinfo=ROME)


def ok(job: str, last: date = TUE, weekdays_only: bool = True) -> JobState:
    return JobState(job, "ok", last, weekdays_only=weekdays_only)


class TestRules:
    def test_previous_business_day_skips_weekend(self) -> None:
        assert previous_business_day(date(2026, 12, 7)) == date(2026, 12, 4)
        assert previous_business_day(TUE) == MON

    def test_all_fine(self) -> None:
        rep = check_health(
            AT, TUE, [ok("prezzi"), ok("cambi", MON)], backup_names=["iip-20261208-230501.dump.gpg"]
        )
        assert rep.ok and rep.ok_jobs == ["prezzi", "cambi"]

    def test_stale_job(self) -> None:
        rep = check_health(AT, TUE, [ok("prezzi", date(2026, 12, 4))])
        assert not rep.ok
        assert rep.problems == ["prezzi: fermo, ultimo aggiornamento riuscito il 04/12/2026"]

    def test_monday_accepts_friday(self) -> None:
        # Lunedi' mattina, prima dell'aggiornamento della sera: venerdi' basta.
        assert check_health(AT, MON, [ok("prezzi", date(2026, 12, 4))]).ok

    def test_daily_job_must_be_fresh_on_weekends(self) -> None:
        sun = date(2026, 12, 6)
        rep = check_health(AT, sun, [ok("backup", date(2026, 12, 4), weekdays_only=False)])
        assert not rep.ok

    def test_failed_last_run_reported_with_short_error(self) -> None:
        js = JobState("macro", "failed", MON, last_error="503 " + "x" * 500)
        rep = check_health(AT, TUE, [js])
        assert len(rep.problems) == 1 and rep.problems[0].startswith("macro: ultima esecuzione")
        assert len(rep.problems[0]) < 220

    def test_failure_already_covered_by_success_is_fine(self) -> None:
        # Curva BCE scaricata alle 9, poi un 503 alle 17 sullo stesso giorno: il dato c'e'.
        same_day = JobState("curva", "failed", TUE, last_error="503", last_run_date=TUE)
        assert check_health(AT, TUE, [same_day]).ok
        newer = JobState("curva", "failed", MON, last_error="503", last_run_date=TUE)
        assert not check_health(AT, TUE, [newer]).ok

    def test_never_ran_and_never_succeeded(self) -> None:
        rep = check_health(
            AT,
            TUE,
            [JobState("a", None, None), JobState("b", "failed", None, last_error="boom")],
        )
        assert rep.problems == ["a: mai eseguito", "b: non e' mai andato a buon fine (boom)"]

    def test_backup_missing_or_old(self) -> None:
        assert check_health(AT, TUE, [], backup_names=[]).problems == [
            "backup: nessun backup trovato"
        ]
        old = check_health(AT, TUE, [], backup_names=["iip-20261201-230000.dump.gpg", "x.txt"])
        assert old.problems == ["backup: l'ultimo e' del 01/12/2026"]
        copy = check_health(
            AT, TUE, [], backup_names=["iip-20261208-230000.dump.gpg"], copy_names=[]
        )
        assert copy.problems == ["copia dei backup: nessun backup trovato"]
        # Backup non attivo: gia' tra i job non attivi, nessun doppio problema.
        assert check_health(AT, TUE, [], backup_names=None).ok

    def test_warnings_do_not_make_it_fail(self) -> None:
        rep = check_health(
            AT,
            TUE,
            [ok("p")],
            disabled=["eodhd: chiave assente"],
            disputed_prices=3,
            new_quarantine={"fred": 2, "sec_edgar": 5},
        )
        assert rep.warnings[1] == (
            "7 dati nuovi in quarantena (formato o valore sospetto): sec_edgar 5, fred 2"
        )
        assert rep.ok and len(rep.warnings) == 2 and rep.inactive == ["eodhd: chiave assente"]
        assert "eodhd" in format_message(rep)
        assert "eodhd" not in format_message(rep, show_inactive=False)


class TestMessage:
    def test_ok_message(self) -> None:
        text = format_message(check_health(AT, TUE, [ok("p"), ok("q")]))
        assert text == (
            "Investment Intelligence, 08/12/2026 23:05: tutto in ordine (2 aggiornamenti riusciti)."
        )

    def test_problem_message(self) -> None:
        rep = check_health(AT, TUE, [JobState("a", None, None)], disputed_prices=1)
        text = format_message(rep)
        assert "1 problemi da guardare" in text
        assert "- a: mai eseguito" in text and "Avvisi:" in text
        assert "ritentati da soli" in text


def transport(
    status: int = 200, body: dict[str, Any] | None = None
) -> tuple[httpx.Client, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(status, json=body if body is not None else {"ok": True})

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


class TestTelegram:
    def test_send(self) -> None:
        client, seen = transport()
        notify.send_telegram("TOKEN", "42", "ciao", client)
        assert seen[0].url.path == "/botTOKEN/sendMessage"
        assert json.loads(seen[0].content)["chat_id"] == "42"

    def test_long_text_is_cut(self) -> None:
        client, seen = transport()
        notify.send_telegram("T", "1", "x" * 10000, client)
        assert len(json.loads(seen[0].content)["text"]) <= notify.MAX_TELEGRAM_CHARS

    def test_error_never_contains_token(self) -> None:
        client, _ = transport(401, {"ok": False, "description": "Unauthorized"})
        with pytest.raises(notify.NotifyError) as exc:
            notify.send_telegram("SEGRETO", "1", "x", client)
        assert "SEGRETO" not in str(exc.value) and "401" in str(exc.value)

        def boom(req: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError(f"impossibile connettersi a {req.url}")

        with pytest.raises(notify.NotifyError) as exc2:
            notify.send_telegram(
                "SEGRETO", "1", "x", httpx.Client(transport=httpx.MockTransport(boom))
            )
        assert "SEGRETO" not in str(exc2.value)

    def test_not_configured(self) -> None:
        with pytest.raises(notify.NotifyError):
            notify.send_telegram("", "1", "x")

    def test_chat_ids(self) -> None:
        body = {
            "ok": True,
            "result": [
                {"message": {"chat": {"id": 7}}},
                {"message": {"chat": {"id": 7}}},
                {"edited_message": {}},
            ],
        }
        client, _ = transport(body=body)
        assert notify.telegram_updates_chat_ids("T", client) == ["7"]


class TestDeliver:
    def report(self, good: bool) -> HealthReport:
        jobs = [ok("p")] if good else [JobState("a", None, None)]
        return check_health(AT, TUE, jobs)

    def test_without_bot_only_log(self) -> None:
        out = health_check.deliver(Settings(_env_file=None), self.report(True))  # type: ignore[call-arg]
        assert out.endswith("non configurato")

    def test_modes_and_failures(self, monkeypatch: pytest.MonkeyPatch) -> None:
        sent: list[str] = []
        monkeypatch.setattr(notify, "send_telegram", lambda t, c, text: sent.append(text))
        s = Settings(
            _env_file=None,
            telegram_bot_token="T",  # noqa: S106
            telegram_chat_id="1",
            notify_mode="problemi",
        )  # type: ignore[call-arg]
        assert "tutto in ordine" in health_check.deliver(s, self.report(True))
        assert sent == []
        assert health_check.deliver(s, self.report(False)) == "messaggio inviato su Telegram"
        assert (
            health_check.deliver(s, self.report(True), force=True)
            == "messaggio inviato su Telegram"
        )
        assert len(sent) == 2

        def fail(*a: Any) -> None:
            raise notify.NotifyError("Telegram non raggiungibile (ConnectError)")

        monkeypatch.setattr(notify, "send_telegram", fail)
        assert "non riuscito" in health_check.deliver(s, self.report(False))
