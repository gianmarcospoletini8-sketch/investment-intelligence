"""Compensi contro risultati (ADR 0074): il compenso "effettivamente pagato" al capo azienda
segue il rendimento per l'azionista? Dati della tabella Pay versus Performance delle
deleghe SEC (DEF 14A), nessuna stima.

Il rendimento totale (TSR) della tabella e' il valore di 100 dollari investiti all'inizio
del primo anno: il rendimento di un anno e' il rapporto fra due valori consecutivi.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from typing import Any, Protocol

MODEL_VERSION = "1.0"
ALIGNED_SHARE = 0.75  # anni in cui compenso pagato e rendimento vanno nello stesso verso
MISALIGNED_SHARE = 0.25
MIN_CHANGES = 2  # servono almeno tre anni (due variazioni) per un giudizio


class PayFactLike(Protocol):
    concept: str
    period_end: date
    value: Decimal


def by_year(facts: Iterable[PayFactLike]) -> dict[date, dict[str, float]]:
    """Ultimo valore noto per anno e voce: le deleghe successive ripetono gli anni passati
    e, se li correggono, vale la correzione (i fatti arrivano in ordine di data di
    conoscenza)."""
    out: dict[date, dict[str, float]] = {}
    for f in facts:
        out.setdefault(f.period_end, {})[f.concept] = float(f.value)
    return dict(sorted(out.items()))


def _ratio(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or b == 0:
        return None
    return a / b


def analyse(facts: Iterable[PayFactLike]) -> dict[str, Any]:
    base: dict[str, Any] = {
        "model_version": MODEL_VERSION,
        "regole": (
            "Allineati se in almeno il "
            f"{ALIGNED_SHARE:.0%} degli anni il compenso effettivamente pagato al capo "
            "azienda sale quando il rendimento per l'azionista e' positivo e scende quando e' "
            f"negativo; disallineati se succede al massimo nel {MISALIGNED_SHARE:.0%}. "
            "Servono almeno tre anni."
        ),
    }
    years = by_year(facts)
    rows: list[dict[str, Any]] = []
    prev: dict[str, float] | None = None
    agree = changes = 0
    for day, v in years.items():
        tsr = v.get("tsr")
        ret = _ratio(tsr, prev.get("tsr") if prev else None)
        ret_peer = _ratio(v.get("tsr_concorrenti"), prev.get("tsr_concorrenti") if prev else None)
        paid, prev_paid = v.get("peo_pagato"), prev.get("peo_pagato") if prev else None
        paid_change = paid - prev_paid if paid is not None and prev_paid is not None else None
        same: bool | None = None
        if ret is not None and paid_change is not None and ret != 1 and paid_change != 0:
            same = (ret > 1) == (paid_change > 0)
            changes += 1
            agree += int(same)
        rows.append(
            {
                "anno": day.isoformat(),
                "peo_totale": v.get("peo_totale"),
                "peo_pagato": paid,
                "pagato_su_totale": _ratio(paid, v.get("peo_totale")),
                "altri_totale": v.get("altri_totale"),
                "altri_pagato": v.get("altri_pagato"),
                "tsr": tsr,
                "rendimento_anno": ret - 1 if ret is not None else None,
                "rendimento_concorrenti_anno": ret_peer - 1 if ret_peer is not None else None,
                "utile_netto": v.get("utile_netto"),
                "misura_scelta": v.get("misura_scelta"),
                "stesso_verso": same,
            }
        )
        prev = v
    if not rows:
        return base | {"anni": [], "giudizio": "non_valutabile", "motivo": "nessun dato"}
    last = rows[-1]
    first_tsr = next((r["tsr"] for r in rows if r["tsr"] is not None), None)
    last_v = years[max(years)]
    out: dict[str, Any] = base | {
        "anni": rows,
        "anni_confrontati": changes,
        "anni_stesso_verso": agree,
        "tsr_finale": last["tsr"],
        "tsr_concorrenti_finale": last_v.get("tsr_concorrenti"),
        "batte_concorrenti": (
            last["tsr"] > last_v["tsr_concorrenti"]
            if last["tsr"] is not None and last_v.get("tsr_concorrenti") is not None
            else None
        ),
        "pagato_su_totale_cumulato": _ratio(
            sum(r["peo_pagato"] for r in rows if r["peo_pagato"] is not None and r["peo_totale"]),
            sum(r["peo_totale"] for r in rows if r["peo_pagato"] is not None and r["peo_totale"]),
        ),
        "tsr_iniziale": first_tsr,
    }
    if changes < MIN_CHANGES:
        return out | {
            "giudizio": "non_valutabile",
            "motivo": f"solo {changes} variazioni annue confrontabili (ne servono {MIN_CHANGES})",
        }
    share = agree / changes
    if share >= ALIGNED_SHARE:
        verdict = "allineati"
    elif share <= MISALIGNED_SHARE:
        verdict = "disallineati"
    else:
        verdict = "misti"
    # Segnale a parte: pagato piu' del dichiarato mentre il titolo fa peggio dei concorrenti.
    attention = bool(
        out["batte_concorrenti"] is False
        and out["pagato_su_totale_cumulato"] is not None
        and out["pagato_su_totale_cumulato"] > 1
    )
    return out | {"giudizio": verdict, "quota_stesso_verso": share, "attenzione": attention}
