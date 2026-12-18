"""Look-through del portafoglio (ADR 0135): cosa si possiede davvero sommando i titoli
comprati direttamente e quelli dentro gli ETF, con i pesi della composizione dell'ETF.

La composizione la fornisce l'utente (file CSV scaricato dal sito dell'emittente: il sito di
iShares non e' raggiungibile dalla piattaforma). Formati letti:
- iShares: alcune righe di intestazione, poi la tabella con ``Ticker``, ``Nome``/``Name``,
  ``Settore``/``Sector``, ``Ponderazione (%)``/``Weight (%)``, ``Area geografica``/``Location``;
- generico: colonne ``ticker``, ``nome``, ``settore``, ``paese``, ``peso`` (in %).
Pesi in percentuale; le righe senza peso valido sono scartate con il motivo. Se la somma non
e' 100 (contanti, derivati, righe tagliate) i pesi restano quelli del file e la differenza e'
mostrata come "non attribuito".
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

MODEL_VERSION = "1.0"
MAX_ROWS = 20_000
TOP = 25

_COLS = {
    "ticker": ("ticker", "codice emittente", "symbol", "simbolo"),
    "nome": ("nome", "name", "descrizione"),
    "settore": ("settore", "sector"),
    "paese": ("area geografica", "location", "paese", "country"),
    "peso": ("ponderazione (%)", "weight (%)", "peso", "peso (%)", "weight", "% of net assets"),
    "classe": ("asset class", "classe di attività", "classe di attivita"),
}


@dataclass(frozen=True)
class Holding:
    ticker: str
    nome: str
    settore: str
    paese: str
    peso: float  # frazione del fondo (0,05 = 5%)


@dataclass
class Parsed:
    holdings: list[Holding] = field(default_factory=list)
    scartate: list[str] = field(default_factory=list)
    formato: str = "sconosciuto"

    @property
    def somma(self) -> float:
        return sum(h.peso for h in self.holdings)


def _num(s: str) -> float | None:
    t = s.strip().replace("%", "").replace("\u00a0", "").replace(" ", "")
    if not t or t in {"-", "--"}:
        return None
    if "," in t and "." in t:
        t = (
            t.replace(".", "").replace(",", ".")
            if t.rfind(",") > t.rfind(".")
            else t.replace(",", "")
        )
    elif "," in t:
        t = t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def _header_index(rows: list[list[str]]) -> int | None:
    for i, r in enumerate(rows[:40]):
        low = [c.strip().lower() for c in r]
        if any(c in _COLS["ticker"] for c in low) and any(c in _COLS["peso"] for c in low):
            return i
    return None


def parse_holdings(text: str) -> Parsed:
    out = Parsed()
    sample = text[:5000]
    delim = ";" if sample.count(";") > sample.count(",") else ","
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter=delim))[:MAX_ROWS]
    h = _header_index(rows)
    if h is None:
        out.scartate.append("intestazione non trovata: servono le colonne ticker e peso (%)")
        return out
    out.formato = "ishares" if h > 0 else "generico"
    header = [c.strip().lower() for c in rows[h]]
    idx = {
        k: next((header.index(n) for n in names if n in header), None) for k, names in _COLS.items()
    }

    def get(r: list[str], k: str) -> str:
        i = idx[k]
        return r[i].strip() if i is not None and i < len(r) else ""

    for n, r in enumerate(rows[h + 1 :], start=h + 2):
        if not any(c.strip() for c in r):
            continue
        ticker, weight = get(r, "ticker"), _num(get(r, "peso"))
        if weight is None:
            if len([c for c in r if c.strip()]) > 2:
                out.scartate.append(f"riga {n}: peso non valido")
            continue  # righe di chiusura (note legali) senza dati
        if not ticker or ticker == "-":
            ticker = get(r, "nome")[:20] or f"riga{n}"
        classe = get(r, "classe").lower()
        settore = get(r, "settore") or (
            "Liquidità" if "cash" in classe or "liquid" in classe else ""
        )
        out.holdings.append(
            Holding(
                ticker=ticker.upper(),
                nome=get(r, "nome"),
                settore=settore or "n.d.",
                paese=get(r, "paese") or "n.d.",
                peso=weight / 100,
            )
        )
    return out


def _norm(t: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", t.upper())


@dataclass(frozen=True)
class Position:
    id: str
    valore: float  # in euro
    settore: str = "n.d."
    paese: str = "n.d."
    composizione: tuple[Holding, ...] | None = None  # None = titolo singolo


def combine(positions: Sequence[Position]) -> dict[str, Any]:
    """Esposizione per titolo sottostante, settore e paese; quanto e' concentrato; quanto gli
    ETF si sovrappongono tra loro."""
    total = sum(p.valore for p in positions if p.valore > 0)
    if total <= 0:
        raise ValueError("serve almeno una posizione con valore positivo")
    by_stock: dict[str, dict[str, Any]] = {}
    by_sector: dict[str, float] = {}
    by_country: dict[str, float] = {}
    unassigned = 0.0

    def add(key: str, nome: str, settore: str, paese: str, eur: float, via: str) -> None:
        row = by_stock.setdefault(
            _norm(key), {"ticker": key, "nome": nome, "valore": 0.0, "via": []}
        )
        row["valore"] += eur
        if nome and not row["nome"]:
            row["nome"] = nome
        if via not in row["via"]:
            row["via"].append(via)
        by_sector[settore] = by_sector.get(settore, 0.0) + eur
        by_country[paese] = by_country.get(paese, 0.0) + eur

    for p in positions:
        if p.valore <= 0:
            continue
        if p.composizione is None:
            add(p.id, "", p.settore, p.paese, p.valore, "diretto")
            continue
        s = sum(h.peso for h in p.composizione)
        for h in p.composizione:
            add(h.ticker, h.nome, h.settore, h.paese, p.valore * h.peso, p.id)
        unassigned += p.valore * max(0.0, 1 - s)

    stocks = sorted(by_stock.values(), key=lambda r: -r["valore"])
    for r in stocks:
        r["peso"] = r["valore"] / total
    funds = [p for p in positions if p.composizione is not None and p.valore > 0]
    overlaps = []
    for i, a in enumerate(funds):
        wa = {_norm(h.ticker): h.peso for h in a.composizione or ()}
        for b in funds[i + 1 :]:
            wb = {_norm(h.ticker): h.peso for h in b.composizione or ()}
            common = set(wa) & set(wb)
            overlaps.append(
                {
                    "a": a.id,
                    "b": b.id,
                    "titoli_comuni": len(common),
                    "sovrapposizione": sum(min(wa[k], wb[k]) for k in common),
                }
            )

    def share(d: dict[str, float]) -> list[dict[str, Any]]:
        return [
            {"nome": k, "valore": v, "peso": v / total}
            for k, v in sorted(d.items(), key=lambda x: -x[1])
        ]

    weights = [r["peso"] for r in stocks]
    return {
        "totale": total,
        "titoli": stocks[:TOP],
        "numero_titoli": len(stocks),
        "primi_10": sum(weights[:10]),
        "concentrazione_hhi": sum(w * w for w in weights),
        "titoli_equivalenti": 1 / sum(w * w for w in weights) if weights else None,
        "settori": share(by_sector),
        "paesi": share(by_country)[:15],
        "non_attribuito": unassigned,
        "sovrapposizioni": overlaps,
        "versione_modello": MODEL_VERSION,
    }
