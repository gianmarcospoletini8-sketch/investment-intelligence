"""Confronto ragionato (ADR 0084): due schede sugli stessi numeri, riga per riga.

Funzione pura: riceve le evidenze delle due schede (id, descrizione, testo, valore) e mette
in fila le stesse voci. Per le voci con una direzione chiara (piu' alto e' meglio, o piu'
basso) Python dice quale dei due e' avanti; per le altre non sceglie.
"""

from __future__ import annotations

from typing import Any

# id della voce -> True se piu' alto e' meglio, False se piu' basso e' meglio
DIRECTION: dict[str, bool] = {
    "rialzo_base": True,
    "distanza_ingresso": False,
    "pilastro.qualita": True,
    "pilastro.prezzo": True,
    "pilastro.rischio": True,
    "fatto.roic": True,
    "fatto.margine_operativo": True,
    "fatto.crescita_ricavi": True,
    "fatto.debito_netto_ebitda": False,
    "fatto.pe": False,
    "fatto.rendimento_fcf": True,
    "fatto.crescita_implicita_nel_prezzo": False,
    "fatto.volatilita_1a": False,
    "fatto.perdita_massima": True,
    "fatto.calo_peggiore_12m": True,
    "fatto.momentum_12_1": True,
    "confidenza": True,
}
SHOWN = (
    "giudizio", "zona", "metodo", "rialzo_base", "distanza_ingresso", "pilastro.qualita",
    "pilastro.prezzo", "pilastro.rischio", "fatto.roic", "fatto.wacc",
    "fatto.margine_operativo", "fatto.crescita_ricavi", "fatto.debito_netto_ebitda", "fatto.pe",
    "fatto.rendimento_fcf", "fatto.crescita_implicita_nel_prezzo", "fatto.beta",
    "fatto.volatilita_1a", "fatto.perdita_massima", "fatto.calo_peggiore_12m",
    "fatto.momentum_12_1", "confidenza",
)  # fmt: skip
TIE = 0.02  # differenze relative sotto il 2% = pari


def _better(key: str, a: float | None, b: float | None) -> str | None:
    up = DIRECTION.get(key)
    if up is None or a is None or b is None:
        return None
    if abs(a - b) <= TIE * max(abs(a), abs(b), 1e-9):
        return "pari"
    return "a" if (a > b) == up else "b"


def table(a: dict[str, dict[str, Any]], b: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """``a`` e ``b``: id -> {"label", "text", "value"}."""
    rows = []
    for key in SHOWN:
        ea, eb = a.get(key), b.get(key)
        if ea is None and eb is None:
            continue
        rows.append(
            {
                "id": key,
                "voce": (ea or eb or {}).get("label"),
                "a": ea["text"] if ea else None,
                "b": eb["text"] if eb else None,
                "meglio": _better(key, (ea or {}).get("value"), (eb or {}).get("value")),
            }
        )
    wins = {k: sum(1 for r in rows if r["meglio"] == k) for k in ("a", "b", "pari")}
    return {"righe": rows, "vantaggi": wins}
