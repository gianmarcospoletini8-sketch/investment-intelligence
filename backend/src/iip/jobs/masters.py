"""``iip maestri``: scarica i portafogli 13F dei grandi gestori e i prezzi dei loro titoli
(ADR 0091). Si puo' rilanciare: i depositi gia' letti non si riscaricano, i prezzi si
aggiornano solo con i giorni nuovi.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any, Protocol

from iip.analysis.masters import (
    KEEP_POSITIONS,
    MODEL,
    MastersData,
    SavedFiling,
    SavedManager,
    SavedPosition,
    instrument,
    load_config,
    load_data,
)
from iip.dal.adapters.sec_13f import Filing, Position
from iip.dal.contracts import Provider, ProviderError
from iip.db.repository import Repository
from iip.engines.decision.strategies import MASTERS_PER_MANAGER
from iip.jobs.tasks import fetch_start, ingest_prices

log = logging.getLogger(__name__)
VERSION = "1.0"
PRICE_YEARS = 15
FORMS = ("13F-HR",)  # le rettifiche possono essere parziali: non si usano


class Sec13fLike(Protocol):
    def filings(self, cik: str) -> list[Filing]: ...
    def positions(self, cik: str, filing: Filing) -> list[Position]: ...


class FigiLike(Protocol):
    def tickers(self, cusips: Sequence[str]) -> dict[str, str | None]: ...


class MastersDownloader:
    def __init__(
        self,
        repo: Repository,
        sec: Sec13fLike,
        figi: FigiLike,
        prices: dict[str, Provider],
        now: Callable[[], datetime],
        say: Callable[[str], None] = log.info,
    ):
        self.repo, self.sec, self.figi, self.prices = repo, sec, figi, prices
        self.now, self.say = now, say

    def _manager(self, cfg: dict[str, Any], old: SavedManager | None) -> SavedManager:
        cik = str(cfg["cik"])
        m = SavedManager(
            cik=cik,
            nome=cfg["nome"],
            persona=cfg.get("persona"),
            filings=list(old.filings) if old else [],
        )
        known = {f.accession for f in m.filings}
        try:
            new = [f for f in self.sec.filings(cik) if f.form in FORMS and f.accession not in known]
        except ProviderError as exc:
            m.error = str(exc)
            return m
        for f in new:
            try:
                pos = self.sec.positions(cik, f)
            except ProviderError as exc:
                self.say(f"{m.nome} {f.accession}: {exc}")
                continue
            total = sum(p.value for p in pos)
            m.filings.append(
                SavedFiling(
                    accession=f.accession,
                    filed=f.filed,
                    accepted=f.accepted,
                    period=f.period,
                    total_value=total,
                    positions=[
                        SavedPosition(cusip=p.cusip, name=p.name, value=p.value)
                        for p in pos[:KEEP_POSITIONS]
                    ],
                )
            )
        m.filings.sort(key=lambda f: (f.accepted, f.accession))
        self.say(f"{m.nome}: {len(m.filings)} depositi ({len(new)} nuovi)")
        return m

    def _needed(self, data: MastersData) -> list[str]:
        """Ticker fra i primi titoli di ogni deposito (quelli che la strategia puo' usare)."""
        out: set[str] = set()
        for m in data.managers:
            for f in m.filings:
                for p in f.positions[: MASTERS_PER_MANAGER * 2]:
                    t = data.cusip_tickers.get(p.cusip)
                    if t:
                        out.add(t)
        return sorted(out)

    def run(self, config_dir: Path, checkpoint: Callable[[], None] | None = None) -> dict[str, Any]:
        started = self.now()
        today = started.date()
        old = load_data(self.repo) or MastersData()
        by_cik = {m.cik: m for m in old.managers}
        data = MastersData(
            cusip_tickers=dict(old.cusip_tickers), price_status=dict(old.price_status)
        )
        for cfg in load_config(config_dir):
            data.managers.append(self._manager(cfg, by_cik.get(str(cfg["cik"]))))
        cusips = sorted(
            {p.cusip for m in data.managers for f in m.filings for p in f.positions}
            - set(data.cusip_tickers)
        )
        if cusips:
            self.say(
                f"OpenFIGI: {len(cusips)} codici CUSIP da tradurre (circa "
                f"{len(cusips) // 250 + 1} minuti)"
            )
            try:
                data.cusip_tickers.update(self.figi.tickers(cusips))
            except ProviderError as exc:
                self.say(f"OpenFIGI: {exc} (si riprova al prossimo lancio)")
        self._save(data, started)
        if checkpoint is not None:
            checkpoint()
        for n, t in enumerate(self._needed(data), 1):
            stored = self.repo.bar_date_range(t)
            start = fetch_start(stored, today, PRICE_YEARS)
            if start <= today:
                try:
                    ingest_prices(self.repo, instrument(t), self.prices, start, today, self.now)
                except ProviderError as exc:
                    self.say(f"{t}: {exc}")
            data.price_status[t] = "ok" if self.repo.bar_date_range(t)[0] else "senza_prezzi"
            if checkpoint is not None and n % 25 == 0:
                self._save(data, started)
                checkpoint()
        run_id = self._save(data, started)
        if checkpoint is not None:
            checkpoint()
        return summary(data, run_id)

    def _save(self, data: MastersData, started: datetime) -> int:
        return self.repo.save_calc_run(
            MODEL,
            VERSION,
            {"gestori": [m.cik for m in data.managers]},
            {"depositi": sum(len(m.filings) for m in data.managers)},
            {"dati": data.model_dump(mode="json")},
            started,
            self.now(),
        )


def summary(data: MastersData, run_id: int | None) -> dict[str, Any]:
    first: date | None = min((f.filed for m in data.managers for f in m.filings), default=None)
    return {
        "calc_run_id": run_id,
        "gestori": [
            {"nome": m.nome, "depositi": len(m.filings), "errore": m.error} for m in data.managers
        ],
        "dal": first.isoformat() if first else None,
        "cusip": len(data.cusip_tickers),
        "cusip_senza_ticker": sum(1 for v in data.cusip_tickers.values() if not v),
        "titoli_con_prezzi": sum(1 for v in data.price_status.values() if v == "ok"),
        "titoli_senza_prezzi": sorted(t for t, v in data.price_status.items() if v != "ok"),
    }


def format_summary(out: dict[str, Any]) -> str:
    lines = [f"Portafogli 13F salvati (calcolo {out['calc_run_id']}), dal {out['dal']}:"]
    for g in out["gestori"]:
        lines.append(
            f"- {g['nome']}: {g['depositi']} depositi"
            + (f" ERRORE {g['errore']}" if g["errore"] else "")
        )
    lines.append(f"Codici CUSIP: {out['cusip']} ({out['cusip_senza_ticker']} senza ticker)")
    lines.append(f"Titoli con prezzi: {out['titoli_con_prezzi']}")
    if out["titoli_senza_prezzi"]:
        lines.append(
            "Senza prezzi (di solito societa' non piu' quotate): "
            + ", ".join(out["titoli_senza_prezzi"])
        )
    lines.append(
        "Ora puoi rifare la Taratura con 'Universo storico': comparira' 'Copia i maestri'."
    )
    return "\n".join(lines)
