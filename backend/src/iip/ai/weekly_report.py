"""Commento di Claude al report settimanale (Fase 5.6, ADR 0037).

Claude riceve solo i fatti della settimana gia' calcolati da Python, come pacchetto di
evidenze con id e testo da citare; il validatore dei numeri della Fase 2 toglie le frasi
con numeri che non tornano. Il commento va in blocco (Batch API, meta' prezzo) con Sonnet,
le istruzioni fisse stanno nel prompt di sistema con il punto di cache.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, Field

from iip.ai.evidence import Evidence, EvidencePack, Kind, category_of, fmt
from iip.ai.llm import Request
from iip.ai.schema import Affermazione
from iip.core.provenance import Nature

PROMPT_VERSION = "5.6-1"
SOURCE = "piattaforma: report settimanale"
MAX_TOKENS = 4000


class ReportSettimanale(BaseModel):
    sintesi: list[Affermazione] = Field(
        description="Una o due frasi: com'e' andata la settimana e cosa conta di piu'."
    )
    da_guardare: list[Affermazione] = Field(
        description="Al massimo tre cose da guardare la settimana prossima, dai fatti."
    )
    conclusione: Affermazione = Field(description="Una o due frasi che tirano le somme.")


SYSTEM = """Sei l'analista di una piattaforma personale di ricerca sugli investimenti. \
Scrivi in italiano semplice, per una persona che non e' un'analista professionista. Frasi \
brevi, tono calmo, niente enfasi.

Ricevi i fatti di una settimana, gia' calcolati dalla piattaforma: movimenti dei titoli \
della watchlist e degli indici di riferimento, schede decisionali cambiate (zona di prezzo, \
giudizio, valore Base), titoli in zona di acquisto, avvisi inviati, portafoglio simulato \
contro il benchmark, decisioni del diario da rivedere e spesa AI del mese. Ogni voce e' \
un'evidenza con un id, un "testo" da citare, una categoria (dato, calcolo, ipotesi) e una \
fonte. Non hai altro: non conosci notizie, cause o prezzi che non siano nel pacchetto, \
quindi non spiegare il perche' dei movimenti se il pacchetto non lo dice.

Regole sui numeri, verificate da un validatore automatico che toglie le frasi sbagliate:
- Usa solo numeri presenti nel campo "testo" (o nella "descrizione") delle evidenze, \
copiati carattere per carattere (es. "+3,2%", "182,35 USD").
- Ogni affermazione con un numero elenca in "evidenze" gli id da cui proviene.
- Non calcolare numeri nuovi: niente differenze, somme o medie. Per un confronto usa le \
parole ("meglio del benchmark", "in calo").
- Scrivi le quantita' piccole a parole ("tre titoli", "una settimana").

Natura: "dato" solo per evidenze di categoria dato, "calcolo" per i risultati della \
piattaforma, "interpretazione" per il tuo giudizio. Una settimana e' un periodo breve: \
non trarre conclusioni sulla strategia da una sola settimana.

Compito:
- "sintesi": una o due frasi su com'e' andata la settimana, partendo da cio' che conta \
di piu' per le decisioni (schede cambiate, titoli in zona di acquisto, portafoglio \
simulato), non dai movimenti piu' grandi in se'.
- "da_guardare": al massimo tre cose concrete per la settimana prossima (decisioni da \
rivedere, titoli vicini al prezzo di ingresso, avvisi), solo se nei fatti.
- "conclusione": una o due frasi. Non dare ordini di acquisto o vendita, non indicare \
prezzi obiettivo, non promettere rendimenti: e' uno strumento personale di ricerca, non \
consulenza finanziaria."""


def _ev(id_: str, label: str, text: str, nature: Nature = Nature.DERIVED) -> Evidence:
    return Evidence(
        id=id_,
        label=label,
        value=None,
        kind=Kind.TEXT,
        text=text,
        nature=nature,
        category=category_of(nature),
        source=SOURCE,
        calc_run_id=0,
    )


def _pct(x: float) -> str:
    s = fmt(x, Kind.PERCENT)
    return s if s.startswith("-") else "+" + s


def build_report_pack(facts: dict[str, Any]) -> EvidencePack:
    """Fatti della settimana -> evidenze da citare (i numeri sono gia' formattati)."""
    ev: list[Evidence] = [
        _ev("periodo", "Settimana del report", f"dal {facts['dal']} al {facts['al']}"),
    ]
    for group, label in (("migliori", "salito"), ("peggiori", "sceso")):
        for m in facts.get(group, []):
            ev.append(
                _ev(
                    f"mov.{m['titolo']}",
                    f"{m['titolo']}: rendimento totale della settimana ({label})",
                    _pct(m["rendimento"]),
                )
            )
    for name, m in (facts.get("riferimenti") or {}).items():
        ev.append(
            _ev(
                f"rif.{name}",
                f"{name} (riferimento): rendimento della settimana",
                _pct(m["rendimento"]),
            )
        )
    for c in facts.get("schede_cambiate", []):
        if c.get("nuova"):
            text = f"nuova scheda: {c['giudizio']}, zona {c['zona']}"
        else:
            bits = []
            if c.get("zona_cambiata"):
                bits.append(f"zona da {c['prima_zona']} a {c['zona']}")
            if c.get("giudizio_cambiato"):
                bits.append(f"giudizio da {c['prima_giudizio']} a {c['giudizio']}")
            if c.get("variazione_base") is not None:
                bits.append(f"valore Base {_pct(c['variazione_base'])}")
            text = "; ".join(bits)
        ev.append(_ev(f"scheda.{c['titolo']}", f"{c['titolo']}: scheda decisionale", text))
    for z in facts.get("in_zona_acquisto", []):
        text = f"{z['zona']}, giudizio {z['giudizio']}"
        if z.get("prezzo") is not None and z.get("valuta"):
            text += f", prezzo {fmt(z['prezzo'], Kind.MONEY, z['valuta'])}"
        if z.get("ingresso") is not None and z.get("valuta"):
            text += f", prezzo di ingresso {fmt(z['ingresso'], Kind.MONEY, z['valuta'])}"
        ev.append(_ev(f"zona.{z['titolo']}", f"{z['titolo']}: in zona di acquisto", text))
    alerts = facts.get("avvisi") or {}
    if alerts.get("totale"):
        ev.append(_ev("avvisi.totale", "Avvisi inviati nella settimana", str(alerts["totale"])))
        for i, t in enumerate(alerts.get("testi", []), 1):
            ev.append(_ev(f"avviso.{i}", "Avviso della settimana", t))
    paper = facts.get("simulato")
    if paper:
        week = paper.get("settimana") or {}
        week_label, total_label = "rendimento della settimana", "rendimento dall'inizio"
        for key, label, val in (
            ("simulato.settimana", f"Portafoglio simulato: {week_label}", week.get("portafoglio")),
            ("benchmark.settimana", f"Benchmark del simulato: {week_label}", week.get("benchmark")),
            ("simulato.totale", f"Portafoglio simulato: {total_label}", paper.get("totale")),
            ("benchmark.totale", f"Benchmark del simulato: {total_label}", paper.get("benchmark_totale")),  # noqa: E501
        ):  # fmt: skip
            if val is not None:
                ev.append(_ev(key, label, _pct(val)))
    for d in facts.get("da_rivedere", []):
        ev.append(
            _ev(
                f"rivedere.{d['id']}",
                f"Decisione del diario su {d['titolo']} da rivedere",
                f"revisione a {d['mesi']} mesi",
            )
        )
    spend = facts.get("spesa_ai")
    if spend:
        spent = fmt(spend["spesa"], Kind.MONEY, "USD")
        cap = fmt(spend["limite"], Kind.MONEY, "USD")
        ev.append(_ev("spesa_ai", "Spesa AI del mese e limite", f"{spent} su {cap}"))
    return EvidencePack(
        instrument="REPORT",
        subject=None,
        currency="EUR",
        as_of=facts["al"],
        fiscal_year_end=None,
        calc_run_ids=(),
        evidence=tuple(ev),
        confidence_ceiling="media",
        confidence_reasons=("una sola settimana di dati",),
    )


def report_messages(pack: EvidencePack, previous: dict[str, Any] | None) -> list[dict[str, Any]]:
    parts = ["Fatti della settimana (JSON):\n" + pack.for_prompt()]
    if previous:
        # Analisi incrementale: la sintesi della settimana prima, solo come contesto.
        parts.append(
            "Sintesi della settimana precedente (contesto, i suoi numeri non vanno citati):\n"
            + json.dumps([a.get("testo") for a in previous.get("sintesi", [])], ensure_ascii=False)
        )
    parts.append("Scrivi il commento della settimana.")
    return [{"role": "user", "content": "\n\n".join(parts)}]


def report_request(
    model: str, effort: str, pack: EvidencePack, previous: dict[str, Any] | None
) -> Request:
    return Request(
        model=model,
        effort=effort,
        max_tokens=MAX_TOKENS,
        system=SYSTEM,
        messages=report_messages(pack, previous),
        schema=ReportSettimanale,
    )
