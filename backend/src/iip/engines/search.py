"""Ricerca rapida di uno strumento per nome, ticker o ISIN (ADR 0096).

Funzione pura: riceve le righe dell'elenco generale (watchlist + universo storico) e
restituisce le migliori corrispondenze in ordine. Nessun dato inventato: si cerca solo tra
cio' che la piattaforma conosce gia'.

Punteggio (piu' basso = migliore):
0 ticker o ISIN identico; 1 ticker che inizia con il testo; 2 simbolo di una fonte identico
(es. ENI.MI); 3 nome che inizia con il testo; 4 una parola del nome inizia con il testo;
5 testo contenuto nel nome; 6 testo contenuto nel ticker. A pari punteggio vengono prima gli
strumenti della watchlist, poi quelli con prezzi, poi in ordine alfabetico.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from typing import Any

MAX_RESULTS = 20
MIN_CHARS = 1


def normalize(text: str | None) -> str:
    """Minuscole, senza accenti e con spazi singoli."""
    if not text:
        return ""
    t = unicodedata.normalize("NFKD", text)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().lower()


def score(query: str, row: Mapping[str, Any]) -> int | None:
    """Punteggio di una riga per il testo gia' normalizzato; None se non corrisponde."""
    if not query:
        return None
    tid = normalize(row.get("id"))
    isin = normalize(row.get("isin"))
    name = normalize(row.get("nome"))
    symbols = [normalize(s) for s in row.get("simboli") or []]
    if query == tid or (isin and query == isin):
        return 0
    if tid.startswith(query):
        return 1
    if query in symbols:
        return 2
    if name.startswith(query):
        return 3
    if any(w.startswith(query) for w in re.split(r"[^a-z0-9]+", name) if w):
        return 4
    if len(query) >= 2 and query in name:
        return 5
    if len(query) >= 2 and (query in tid or any(query in s for s in symbols)):
        return 6
    return None


def search(
    query: str, rows: Iterable[Mapping[str, Any]], limit: int = MAX_RESULTS
) -> list[dict[str, Any]]:
    """Le righe che corrispondono a ``query``, le migliori prima, al massimo ``limit``."""
    q = normalize(query)
    if len(q) < MIN_CHARS:
        return []
    found: list[tuple[tuple[int, int, int, str], dict[str, Any]]] = []
    for row in rows:
        s = score(q, row)
        if s is None:
            continue
        key = (
            s,
            0 if row.get("in_watchlist") else 1,
            0 if row.get("dati_al") else 1,
            str(row.get("id")),
        )
        found.append((key, {**row, "punteggio": s}))
    found.sort(key=lambda x: x[0])
    return [r for _, r in found[: max(1, limit)]]
