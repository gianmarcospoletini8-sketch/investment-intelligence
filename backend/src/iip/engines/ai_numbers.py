"""Verifica dei numeri dell'AI (ADR 0081): riepilogo di quante frasi scritte da Claude
avevano numeri che non tornavano con i dati di Python, per lavoro e per regola. Funzioni
pure sui risultati del validatore salvati con ogni testo."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Any, Protocol

MODEL_VERSION = "1.0"
LABELS = {
    "commento": "Commento alla scheda",
    "avvocato": "Avvocato del diavolo",
    "prova": "Prova alla cieca",
    "report": "Report settimanale",
    "rischi": "Rischi nuovi del 10-K",
    "movimento": "Perche' si e' mosso",
    "assenza": "Cosa mi sono perso",
    "confronto": "Confronto ragionato",
    "bilancio": "Bilancio del trimestre",
}
RULES = {
    "numero_non_corrispondente": "numero assente dai dati citati",
    "numero_senza_fonte": "numero senza dati citati",
    "segno_non_corrispondente": "segno opposto ai dati",
    "evidenza_sconosciuta": "cita un dato che non esiste",
    "natura_incoerente": "ipotesi presentata come dato",
}
MAX_EXAMPLES = 20


class TextLike(Protocol):
    created_at: datetime
    kind: str
    instrument: str
    validation: dict[str, Any]


def _first(v: dict[str, Any]) -> dict[str, Any]:
    first = v.get("first") or {}
    return first if isinstance(first, dict) else {}


def summary(texts: Iterable[TextLike]) -> dict[str, Any]:
    per_kind: dict[str, dict[str, Any]] = {}
    examples: list[dict[str, Any]] = []
    for t in texts:
        first = _first(t.validation or {})
        if not first:
            continue
        violations = [v for v in first.get("violations") or [] if v.get("where") != "confidenza"]
        k = per_kind.setdefault(
            t.kind,
            {"tipo": t.kind, "nome": LABELS.get(t.kind, t.kind), "testi": 0,
             "frasi_controllate": 0, "frasi_con_errori": 0, "per_regola": {}},
        )  # fmt: skip
        k["testi"] += 1
        k["frasi_controllate"] += int(first.get("statements_checked", 0))
        k["frasi_con_errori"] += len({v.get("where") for v in violations})
        for v in violations:
            rule = str(v.get("rule"))
            k["per_regola"][rule] = k["per_regola"].get(rule, 0) + 1
            examples.append(
                {
                    "quando": t.created_at.isoformat(),
                    "tipo": LABELS.get(t.kind, t.kind),
                    "titolo": t.instrument,
                    "dove": v.get("where"),
                    "regola": RULES.get(rule, rule),
                    "dettaglio": v.get("detail"),
                }
            )
    rows = sorted(per_kind.values(), key=lambda r: r["tipo"])
    for r in rows:
        checked = r["frasi_controllate"]
        r["quota_errori"] = r["frasi_con_errori"] / checked if checked else None
    total = sum(r["frasi_controllate"] for r in rows)
    wrong = sum(r["frasi_con_errori"] for r in rows)
    return {
        "model_version": MODEL_VERSION,
        "lavori": rows,
        "frasi_controllate": total,
        "frasi_con_errori": wrong,
        "quota_errori": wrong / total if total else None,
        "esempi": sorted(examples, key=lambda e: e["quando"], reverse=True)[:MAX_EXAMPLES],
    }
