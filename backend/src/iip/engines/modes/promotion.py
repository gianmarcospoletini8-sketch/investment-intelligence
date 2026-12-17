"""Quale strategia puo' guidare il satellite (ADR 0055). Motore puro.

Una strategia della Taratura (ADR 0033) e' **promossa** solo se, nelle ultime tarature con
l'universo storico (titoli che a ogni data erano davvero nell'S&P 500, imposte italiane):

1. esiste una taratura di almeno 10 anni e una di almeno 16;
2. in **entrambe** batte l'S&P 500 (``indice_SPY``) **in tutte e due le meta'** del periodo;
3. nella taratura piu' lunga la probabilita' che batta l'indice per merito, corretta per il
   numero di prove fatte (Sharpe sgonfiato, ADR 0043), e' almeno del 95%.

Fra le promosse si sceglie quella con il margine minimo (meta' peggiore) piu' alto. Se
nessuna e' promossa, il satellite resta nell'ETF mondiale: meglio non tentare che tentare
con una regola che il passato non sostiene.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict

from iip.engines.decision.trials import STRONG

CANDIDATES = ("momentum", "qualita_momentum", "rotazione_etf", "multifattore", "maestri")
REFERENCE = "indice_SPY"
SHORT_YEARS = 10
LONG_YEARS = 16
STALE_DAYS = 100  # pesi piu' vecchi di un trimestre: rifare la taratura


class RunSummary(BaseModel):
    """Il necessario di una taratura salvata (calc_run ``taratura``)."""

    model_config = ConfigDict(frozen=True)

    run_id: int
    created: str
    years: int
    historical: bool
    taxes: bool
    halves: dict[str, list[float | None]]  # chiave risultato -> rendimento annuo delle meta'
    annual: dict[str, float | None]
    drawdown: dict[str, float]
    probability: dict[str, float]  # chiave risultato -> probabilita' corretta
    latest_weights: dict[str, dict[str, Any]]  # strategia -> {"data", "pesi"}


def summarize(run_id: int, output: Mapping[str, Any], params: Mapping[str, Any]) -> RunSummary:
    sim = output.get("simulazione") or {}
    res = sim.get("risultati") or []
    trials = (sim.get("prove") or {}).get("per_combinazione") or {}
    return RunSummary(
        run_id=run_id,
        created=str(output.get("creata", "")),
        years=int(output.get("anni") or params.get("anni") or 0),
        historical=bool(params.get("universo_storico") or output.get("universo_storico")),
        taxes=bool(output.get("imposte", params.get("imposte", False))),
        halves={r["key"]: list(r.get("half_returns") or []) for r in res},
        annual={r["key"]: r.get("annual_return") for r in res},
        drawdown={r["key"]: float(r.get("max_drawdown") or 0.0) for r in res},
        probability={k: float(v.get("probabilita") or 0.0) for k, v in trials.items()},
        latest_weights=dict((sim.get("strategie") or {}).get("ultimi_pesi") or {}),
    )


class Check(BaseModel):
    model_config = ConfigDict(frozen=True)

    prova: str
    superata: bool | None  # None = non ancora possibile (manca la taratura)
    dettaglio: str


class Verdict(BaseModel):
    model_config = ConfigDict(frozen=True)

    strategia: str
    promossa: bool
    margine: float | None  # eccesso annuo minimo sulle meta' (punti, es. 0.012)
    controlli: list[Check]


class Promotion(BaseModel):
    model_config = ConfigDict(frozen=True)

    scelta: str | None
    verdetti: list[Verdict]
    taratura_breve: int | None  # calc_run usati
    taratura_lunga: int | None
    pesi: dict[str, Any] | None  # ultimi pesi della scelta {"data", "pesi"}
    avvisi: list[str]


def _pick(runs: Sequence[RunSummary], lo: int, hi: int | None) -> RunSummary | None:
    ok = [r for r in runs if r.historical and r.years >= lo and (hi is None or r.years < hi)]
    return max(ok, key=lambda r: r.run_id) if ok else None


def _halves(run: RunSummary, key: str) -> tuple[bool | None, float | None, str]:
    s, ref = run.halves.get(key), run.halves.get(REFERENCE)
    if not s or not ref or len(s) != 2 or len(ref) != 2 or None in s or None in ref:
        return None, None, f"meta' non disponibili nella taratura a {run.years} anni"
    d = [float(a) - float(b) for a, b in zip(s, ref, strict=True)]  # type: ignore[arg-type]
    txt = (
        f"{run.years} anni: prima meta' {d[0] * 100:+.1f} punti l'anno, seconda "
        f"{d[1] * 100:+.1f} rispetto all'S&P 500"
    )
    return d[0] > 0 and d[1] > 0, min(d), txt


def evaluate(runs: Sequence[RunSummary]) -> Promotion:
    short = _pick(runs, SHORT_YEARS, LONG_YEARS)
    long = _pick(runs, LONG_YEARS, None)
    warnings: list[str] = []
    if short is None:
        warnings.append("Manca una taratura di 10 anni con l'universo storico.")
    if long is None:
        warnings.append("Manca una taratura di 16 anni con l'universo storico.")
    for r in (short, long):
        if r is not None and not r.taxes:
            warnings.append(f"La taratura a {r.years} anni e' al lordo delle imposte.")
    verdicts: list[Verdict] = []
    for s in CANDIDATES:
        key = f"strategia_{s}"
        checks: list[Check] = []
        margins: list[float] = []
        for label, run in (("10 anni", short), ("16 anni", long)):
            if run is None:
                checks.append(
                    Check(
                        prova=f"Batte l'S&P 500 in entrambe le meta' ({label})",
                        superata=None,
                        dettaglio="taratura non ancora fatta",
                    )
                )
                continue
            ok, m, txt = _halves(run, key)
            checks.append(
                Check(
                    prova=f"Batte l'S&P 500 in entrambe le meta' ({label})",
                    superata=ok,
                    dettaglio=txt,
                )
            )
            if m is not None:
                margins.append(m)
        ref_run = long or short
        if ref_run is not None and key in ref_run.probability:
            p = ref_run.probability[key]
            checks.append(
                Check(
                    prova="Merito e non fortuna (Sharpe sgonfiato dal numero di prove)",
                    superata=p >= STRONG,
                    dettaglio=f"probabilita' {p * 100:.0f}% (serve almeno {STRONG * 100:.0f}%) "
                    f"nella taratura a {ref_run.years} anni",
                )
            )
        else:
            checks.append(
                Check(
                    prova="Merito e non fortuna (Sharpe sgonfiato dal numero di prove)",
                    superata=None,
                    dettaglio="non calcolato",
                )
            )
        promoted = all(c.superata is True for c in checks)
        verdicts.append(
            Verdict(
                strategia=s,
                promossa=promoted,
                margine=min(margins) if margins else None,
                controlli=checks,
            )
        )
    winners = [v for v in verdicts if v.promossa]
    choice = (
        max(winners, key=lambda v: (v.margine or 0.0, v.strategia)).strategia if winners else None
    )
    weights = None
    if choice is not None:
        src = long if long is not None and choice in long.latest_weights else short
        weights = src.latest_weights.get(choice) if src is not None else None
    return Promotion(
        scelta=choice,
        verdetti=verdicts,
        taratura_breve=short.run_id if short else None,
        taratura_lunga=long.run_id if long else None,
        pesi=weights,
        avvisi=warnings,
    )
