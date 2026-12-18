"""Calcolatore BTP e titoli di Stato (ADR 0126): rendimento, duration, rischio tasso e
confronto con la curva BCE AAA e con un conto deposito."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from iip.db.repository import Repository
from iip.engines import bonds

CURVE_SUBJECT = "ECB:YC_AAA"
CURVE_METRICS = ["spot_3M", "spot_1Y", "spot_2Y", "spot_5Y", "spot_10Y", "spot_30Y"]
CURVE_MAX_LAG_DAYS = 10
_MAT = re.compile(r"^spot_(\d{1,2})([YM])$")
DISCLAIMER = (
    "Calcolo su dati che inserisci tu (prezzo, cedola, scadenza): non e' una quotazione. "
    "Imposta 12,5% sui titoli di Stato italiani e white list, 26% sul conto deposito, bollo "
    "0,2% l'anno su entrambi. Non considera commissioni ne' inflazione. La curva BCE AAA e' "
    "quella dei Paesi dell'area euro con rating AAA: la differenza con il tuo titolo e' una "
    "stima dello spread, non quella ufficiale. Strumento di ricerca, non consulenza finanziaria."
)


def _years(metric: str) -> float | None:
    m = _MAT.match(metric)
    if not m:
        return None
    n = int(m.group(1))
    return n / 12 if m.group(2) == "M" else float(n)


def aaa_curve(repo: Repository, as_of: datetime) -> tuple[dict[float, float], date | None]:
    """Ultima curva BCE AAA (tassi annui effettivi) con il giorno a cui si riferisce."""
    facts = repo.subject_facts_as_of(CURVE_SUBJECT, CURVE_METRICS, as_of)
    if not facts:
        return {}, None
    last = max(f.period.end for f in facts)
    if (as_of.date() - last).days > CURVE_MAX_LAG_DAYS:
        return {}, None
    curve: dict[float, float] = {}
    for f in facts:
        y = _years(f.metric)
        if y is not None and f.period.end == last:
            curve[y] = bonds.continuous_to_annual(float(f.value) / 100)
    return curve, last


def view(
    repo: Repository,
    clean_price: float,
    coupon: float,
    maturity: date,
    settlement: date,
    freq: int,
    tax: float,
    deposit_rate: float | None,
    as_of: datetime,
) -> dict[str, Any]:
    out = bonds.analyse(clean_price, coupon, maturity, settlement, freq, tax, deposit_rate)
    curve, day = aaa_curve(repo, as_of)
    ref = bonds.interpolate(curve, out["anni_alla_scadenza"])
    out["curva_aaa"] = (
        None
        if ref is None
        else {
            "del": day.isoformat() if day else None,
            "tasso_stessa_scadenza": ref,
            "spread_stimato": out["rendimento_lordo_annuo_effettivo"] - ref,
            "punti": {f"{k:g}": v for k, v in sorted(curve.items())},
        }
    )
    out.update(
        {
            "input": {
                "prezzo": clean_price,
                "cedola": coupon,
                "scadenza": maturity.isoformat(),
                "acquisto": settlement.isoformat(),
                "frequenza": freq,
            },
            "versione_modello": bonds.MODEL_VERSION,
            "avvertenza": DISCLAIMER,
        }
    )
    return out
