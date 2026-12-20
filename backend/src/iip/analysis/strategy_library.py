"""Modalita' "Strategie d'investimento" (ADR 0100): le schede di ``config/strategie`` e le
prove di ogni strategia nelle ultime tarature con l'universo storico.

Ogni scheda e' un file Markdown con un'intestazione ``---`` di righe ``chiave: valore``
(``id``, ``titolo``, ``famiglia``, ``esito``, ``prova``, ``origine``, ``autori``). ``prova``
elenca le righe della taratura che la mettono alla prova (es. ``strategia_momentum``).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from iip.db.repository import Repository
from iip.engines.decision.strategies import STRATEGY_LABELS
from iip.engines.modes.promotion import (
    CALMER,
    EVEN_MARGIN,
    LONG_YEARS,
    REFERENCE,
    SHORT_YEARS,
    RunSummary,
    _pick,
    judge,
    summarize,
)

FOLDER = "strategie"
CALIBRATION_MODEL = "taratura"
RUNS_TO_READ = 30
OUTCOMES = {
    "batte": "Ha battuto il mercato",
    "pari_meno_rischio": "Pari con meno rischio",
    "misto": "Risultati misti",
    "non_replicabile": "Non replicabile",
    "riferimento": "Riferimento",
    "guida": "Guida",
}
FAMILIES = (
    "guida",
    "nuove strategie",
    "indici e portafogli",
    "fattori",
    "tendenza e allocazione",
    "grandi investitori ed eventi",
    "comportamento",
)
_HEADER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
_ID = re.compile(r"^[a-z0-9-]+$")
DISCLAIMER = (
    "Le schede riassumono ricerche pubblicate e risultati dichiarati, con le fonti. I risultati "
    "passati non garantiscono quelli futuri e le prove della Taratura sono simulazioni: "
    "niente di questa pagina e' un consiglio d'investimento."
)


def parse(text: str) -> tuple[dict[str, Any], str]:
    """Intestazione e testo di una scheda. Intestazione assente o senza ``id``: ValueError."""
    m = _HEADER.match(text.replace("\r\n", "\n"))
    if not m:
        raise ValueError("manca l'intestazione ---")
    meta: dict[str, Any] = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    if not _ID.match(str(meta.get("id", ""))):
        raise ValueError("id mancante o non valido")
    meta["prova"] = [x.strip() for x in str(meta.get("prova", "")).split(",") if x.strip()]
    body = text.replace("\r\n", "\n")[m.end() :].strip()
    return meta, body


def summary_of(body: str) -> str:
    """Il primo paragrafo dopo "## In breve" (o il primo paragrafo)."""
    part = body.split("## In breve", 1)[-1]
    for para in part.split("\n\n"):
        p = para.strip()
        if p and not p.startswith("#"):
            return re.sub(r"\*\*(.+?)\*\*", r"\1", " ".join(p.split()))
    return ""


def load_catalog(config_dir: Path) -> list[tuple[dict[str, Any], str]]:
    folder = config_dir / FOLDER
    out: list[tuple[dict[str, Any], str]] = []
    if not folder.is_dir():
        return out
    for path in sorted(folder.glob("*.md")):
        try:
            meta, body = parse(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        meta["file"] = path.name
        out.append((meta, body))
    return out


def _runs(repo: Repository) -> tuple[RunSummary | None, RunSummary | None]:
    runs = [
        summarize(r.id, r.output or {}, r.params or {})
        for r in repo.calc_runs(limit=RUNS_TO_READ, model_name=CALIBRATION_MODEL)
    ]
    return _pick(runs, SHORT_YEARS, LONG_YEARS), _pick(runs, LONG_YEARS, None)


def _numbers(run: RunSummary | None, key: str) -> dict[str, Any] | None:
    if run is None or key not in run.annual:
        return None
    return {
        "anni": run.years,
        "rendimento_annuo": run.annual.get(key),
        "meta": run.halves.get(key),
        "volatilita": run.volatility.get(key),
        "perdita_massima": run.drawdown.get(key),
        "indice": {
            "rendimento_annuo": run.annual.get(REFERENCE),
            "meta": run.halves.get(REFERENCE),
            "volatilita": run.volatility.get(REFERENCE),
            "perdita_massima": run.drawdown.get(REFERENCE),
        },
    }


def _label(key: str) -> str:
    if key.startswith("strategia_"):
        return STRATEGY_LABELS.get(key.removeprefix("strategia_"), key)
    if key.startswith("classico_"):
        return "Portafoglio classico " + key.removeprefix("classico_").replace("_", "/")
    if key.startswith("etf_"):
        return "ETF " + key.removeprefix("etf_")
    if key.startswith("indice_"):
        return "Indice " + key.removeprefix("indice_")
    if key == "pesi_uguali":
        return "Universo storico a pesi uguali"
    return key


def _test(short: RunSummary | None, long: RunSummary | None, key: str) -> dict[str, Any]:
    v = judge(short, long, key, key)
    tested = any(_numbers(r, key) for r in (short, long))
    if key == REFERENCE:
        verdict = "riferimento"
    elif not tested:
        verdict = "non_provata"
    elif v.promossa:
        verdict = "batte"
    elif v.pari_meno_rischio:
        verdict = "pari_meno_rischio"
    elif v.pari_meno_rischio is False and any(c.superata is False for c in v.controlli):
        verdict = "non_supera"
    else:
        verdict = "incompleta"
    return {
        "chiave": key,
        "nome": _label(key),
        "esito": verdict,
        "dieci_anni": _numbers(short, key),
        "sedici_anni": _numbers(long, key),
        "controlli": [c.model_dump() for c in v.controlli],
        "controlli_rischio": [c.model_dump() for c in v.controlli_rischio],
    }


def overview(repo: Repository, config_dir: Path) -> dict[str, Any]:
    short, long = _runs(repo)
    items = []
    for meta, body in load_catalog(config_dir):
        items.append(
            {
                "id": meta["id"],
                "titolo": meta.get("titolo", meta["id"]),
                "famiglia": meta.get("famiglia", ""),
                "esito": meta.get("esito", ""),
                "esito_nome": OUTCOMES.get(str(meta.get("esito", "")), ""),
                "origine": meta.get("origine", ""),
                "autori": meta.get("autori", ""),
                "sommario": summary_of(body),
                "prove": [_test(short, long, k) for k in meta["prova"]],
            }
        )
    order = {f: i for i, f in enumerate(FAMILIES)}
    return {
        "schede": items,
        "famiglie": sorted({i["famiglia"] for i in items}, key=lambda f: order.get(f, 99)),
        "esiti": OUTCOMES,
        "tarature": {
            "dieci_anni": {"id": short.run_id, "creata": short.created} if short else None,
            "sedici_anni": {"id": long.run_id, "creata": long.created} if long else None,
        },
        "regole": {
            "pari_margine": EVEN_MARGIN,
            "volatilita_massima": CALMER,
        },
        "avvertenza": DISCLAIMER,
    }


def detail(repo: Repository, config_dir: Path, sid: str) -> dict[str, Any]:
    """Una scheda completa; LookupError se non esiste."""
    for meta, body in load_catalog(config_dir):
        if meta["id"] == sid:
            short, long = _runs(repo)
            return {
                "id": sid,
                "titolo": meta.get("titolo", sid),
                "famiglia": meta.get("famiglia", ""),
                "esito": meta.get("esito", ""),
                "esito_nome": OUTCOMES.get(str(meta.get("esito", "")), ""),
                "origine": meta.get("origine", ""),
                "autori": meta.get("autori", ""),
                "testo": body,
                "prove": [_test(short, long, k) for k in meta["prova"]],
                "avvertenza": DISCLAIMER,
            }
    raise LookupError(f"scheda {sid} non trovata")
