"""Scheda decisionale di un titolo (ADR 0025).

Regole, tutte scritte qui e nella metodologia:

- **Pilastri 0-100**: qualita', prezzo e rischio sono il punteggio z del titolo nel suo
  settore (o nell'universo) trasformato in percentile della normale: 50 = nella media,
  84 = una deviazione standard sopra. Il contesto (andamento a 12 mesi) e' solo
  informativo e non entra nel giudizio.
- **Livello di qualita'**: alta da 60, media da 40, bassa sotto, con un ancoraggio
  assoluto al rendimento del capitale: ROIC sotto il WACC = "bassa"; ROIC almeno 10 punti
  sopra il WACC = almeno "media"; almeno 25 punti sopra = "alta". Con pochi titoli per
  settore, tutti eccellenti, il solo confronto relativo metterebbe qualcuno in "bassa".
- **Valore di riferimento**: lo scenario Base del DCF; se il DCF non e' disponibile o non
  e' positivo, la mediana dei valori impliciti dai multipli dei concorrenti (con il primo e
  il terzo quartile al posto di Bear e Bull).
- **Prezzo di ingresso** = Base x (1 - margine di sicurezza); margine 20/30/40% per
  qualita' alta/media/bassa (40% se la qualita' non e' nota), +5 punti se il Bull vale
  oltre il doppio del Bear, +5 punti se DCF e multipli distano oltre il 40%.
- **Zone**: sotto il Bear, zona di ingresso (fino al prezzo di ingresso), sconto modesto
  (fino al Base), prezzo pieno (fino al Bull), sopra il Bull.
- **Confidenza 0-1**: il minimo tra qualita' dei prezzi e del bilancio, ridotto (x0,85) per
  DCF e multipli in disaccordo, per Bull oltre il doppio del Bear e per il ripiego sui
  multipli. Alta da 0,75, media da 0,50, bassa sotto; sotto 0,30 il giudizio e' "non
  valutabile". I titoli europei con una sola fonte di prezzi partono da circa 0,39: restano
  valutabili, con confidenza bassa, anche con una riduzione; con due no.
"""

from __future__ import annotations

import math
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

MODEL_VERSION = "1.2"  # 1.2: valori fuori scala rispetto al prezzo scartati
# 1.1: ancoraggio assoluto della qualita' al ROIC - WACC
# Un valore Base oltre 10 volte il prezzo (o sotto un decimo) indica quasi sempre un errore
# nei dati (unita', azioni, utili di un anno eccezionale), non un'occasione: il metodo si scarta.
SCALE_MAX = 10.0

QUALITY_HIGH = 60.0
QUALITY_MEDIUM = 40.0
# Ancoraggio assoluto (ADR 0025, aggiornamento): il confronto nel settore non puo' dare
# qualita' bassa a chi rende molto piu' del costo del capitale.
SPREAD_FLOOR_MEDIUM = 0.10  # ROIC - WACC da 10 punti: almeno media
SPREAD_FLOOR_HIGH = 0.25  # ROIC - WACC da 25 punti: alta
MARGIN_BY_QUALITY = {"alta": 0.20, "media": 0.30, "bassa": 0.40}
MARGIN_UNKNOWN_QUALITY = 0.40
MARGIN_STEP = 0.05
WIDE_RANGE_RATIO = 2.0  # Bull / Bear oltre il quale la stima e' molto incerta
METHODS_GAP = 0.40  # distanza relativa DCF / multipli oltre la quale c'e' disaccordo
CONF_PENALTY = 0.85
CONF_HIGH = 0.75
CONF_MEDIUM = 0.50
CONF_MIN = 0.30


class Zone(StrEnum):
    BELOW_BEAR = "sotto_bear"
    ENTRY = "zona_ingresso"
    MODEST = "sconto_modesto"
    FULL = "prezzo_pieno"
    ABOVE_BULL = "sopra_bull"


ZONE_LABELS = {
    Zone.BELOW_BEAR: "Sotto il Bear",
    Zone.ENTRY: "Zona di ingresso",
    Zone.MODEST: "Sconto modesto",
    Zone.FULL: "Prezzo pieno",
    Zone.ABOVE_BULL: "Sopra il Bull",
}

# (livello di qualita', colonna di prezzo) -> giudizio sintetico
_COLUMN = {
    Zone.BELOW_BEAR: 0,
    Zone.ENTRY: 0,
    Zone.MODEST: 1,
    Zone.FULL: 2,
    Zone.ABOVE_BULL: 2,
}
JUDGMENTS = {
    "alta": ("Qualita' a prezzo interessante", "Qualita', prezzo da attendere", "Qualita' cara"),
    "media": ("Interessante con cautela", "Da seguire", "Cara"),
    "bassa": ("Economica ma fragile", "Poco interessante", "Da evitare a questo prezzo"),
}
NOT_EVALUABLE = "Non valutabile"


class Method(StrEnum):
    DCF = "dcf"
    MULTIPLES = "multipli"


class ValueRange(BaseModel):
    """Valori per azione nella valuta della valutazione."""

    model_config = ConfigDict(frozen=True)

    bear: float
    base: float
    bull: float


class DecisionInput(BaseModel):
    """Tutto cio' che serve alla scheda, gia' letto e calcolato as-of."""

    model_config = ConfigDict(frozen=True)

    id: str
    sector: str | None = None
    currency: str  # valuta della valutazione (del bilancio)
    price: float  # nella valuta della valutazione
    price_date: str
    dcf: ValueRange | None = None
    dcf_reason: str | None = None
    multiples: ValueRange | None = None  # Q1 / mediana / Q3 dei valori impliciti
    multiples_reason: str | None = None
    # punteggi z (None = non calcolabile) e gruppo di confronto
    z_quality: float | None = None
    z_price: float | None = None
    z_risk: float | None = None
    z_context: float | None = None
    compared_with: str = ""
    roic: float | None = None
    wacc: float | None = None
    price_quality: float = 1.0
    statement_quality: float = 1.0
    quality_notes: tuple[str, ...] = ()
    facts: dict[str, float | None] = Field(default_factory=dict)  # valori mostrati


class Pillar(BaseModel):
    model_config = ConfigDict(frozen=True)

    score: float | None  # 0-100
    level: str | None  # alta/media/bassa (per il rischio: basso/medio/alto)
    reason: str | None = None


class DecisionCard(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    sector: str | None
    currency: str
    price: float
    price_date: str
    method: Method | None
    values: ValueRange | None
    other_method_base: float | None  # Base dell'altro metodo, per confronto
    methods_gap: float | None  # |DCF / multipli - 1|
    method_notes: list[str]  # perche' un metodo manca
    quality: Pillar
    price_pillar: Pillar
    risk: Pillar
    context: Pillar
    margin_of_safety: float | None
    margin_reasons: list[str]
    entry_price: float | None
    distance_to_entry: float | None  # prezzo / ingresso - 1
    upside_to_base: float | None  # Base / prezzo - 1
    zone: Zone | None
    zone_label: str | None
    judgment: str
    confidence: float
    confidence_level: str
    confidence_reasons: list[str]
    compared_with: str
    facts: dict[str, float | None]
    reasons: list[str]  # perche' non valutabile, se lo e'
    model_version: str = MODEL_VERSION


def percentile(z: float | None) -> float | None:
    """Punteggio z -> 0-100 (funzione di ripartizione della normale)."""
    if z is None or math.isnan(z):
        return None
    return round(50 * (1 + math.erf(z / math.sqrt(2))), 1)


def quality_level(score: float | None, roic: float | None, wacc: float | None) -> str | None:
    if score is None:
        return None
    relative = "alta" if score >= QUALITY_HIGH else "media" if score >= QUALITY_MEDIUM else "bassa"
    if roic is None or wacc is None:
        return relative
    spread = roic - wacc
    if spread < 0:
        return "bassa"
    if spread >= SPREAD_FLOOR_HIGH:
        return "alta"
    if spread >= SPREAD_FLOOR_MEDIUM and relative == "bassa":
        return "media"
    return relative


def _risk_level(score: float | None) -> str | None:
    if score is None:
        return None
    # punteggio alto = rischio basso
    return "basso" if score >= QUALITY_HIGH else "medio" if score >= QUALITY_MEDIUM else "alto"


def _level(score: float | None) -> str | None:
    if score is None:
        return None
    return "alto" if score >= QUALITY_HIGH else "medio" if score >= QUALITY_MEDIUM else "basso"


def choose_values(
    dcf: ValueRange | None, multiples: ValueRange | None
) -> tuple[Method | None, ValueRange | None, float | None]:
    """Metodo di riferimento, valori, Base dell'altro metodo."""
    if dcf is not None and dcf.base > 0:
        return Method.DCF, dcf, multiples.base if multiples else None
    if multiples is not None and multiples.base > 0:
        return Method.MULTIPLES, multiples, dcf.base if dcf else None
    return None, None, None


def wide_range(v: ValueRange) -> bool:
    return v.bear <= 0 or v.bull > WIDE_RANGE_RATIO * v.bear


def margin_of_safety(
    q_level: str | None, values: ValueRange, gap: float | None
) -> tuple[float, list[str]]:
    reasons: list[str] = []
    if q_level is None:
        m = MARGIN_UNKNOWN_QUALITY
        reasons.append(f"qualita' non nota: {m:.0%}")
    else:
        m = MARGIN_BY_QUALITY[q_level]
        reasons.append(f"qualita' {q_level}: {m:.0%}")
    if wide_range(values):
        m += MARGIN_STEP
        reasons.append(f"Bull oltre il doppio del Bear: +{MARGIN_STEP * 100:.0f} punti")
    if gap is not None and gap > METHODS_GAP:
        m += MARGIN_STEP
        reasons.append(f"DCF e multipli distano oltre il 40%: +{MARGIN_STEP * 100:.0f} punti")
    return round(m, 4), reasons


def zone_of(price: float, values: ValueRange, entry: float) -> Zone:
    if price < values.bear:
        return Zone.BELOW_BEAR
    if price <= entry:
        return Zone.ENTRY
    if price <= values.base:
        return Zone.MODEST
    if price <= values.bull:
        return Zone.FULL
    return Zone.ABOVE_BULL


def confidence_level(c: float) -> str:
    return "alta" if c >= CONF_HIGH else "media" if c >= CONF_MEDIUM else "bassa"


def out_of_scale(v: ValueRange | None, price: float) -> str | None:
    """Motivo se il Base e' fuori scala rispetto al prezzo, altrimenti None."""
    if v is None or v.base <= 0 or price <= 0:
        return None
    ratio = v.base / price
    if ratio > SCALE_MAX or ratio < 1 / SCALE_MAX:
        return (
            f"valore Base {ratio:.3g} volte il prezzo: fuori scala, probabile errore nei dati "
            "(unita', azioni o utili eccezionali)"
        )
    return None


def screen_scale(x: DecisionInput) -> DecisionInput:
    """Scarta DCF o multipli fuori scala, con il motivo al posto del valore."""
    upd: dict[str, object] = {}
    if (r := out_of_scale(x.dcf, x.price)) is not None:
        upd.update(dcf=None, dcf_reason=f"DCF {r}")
    if (r := out_of_scale(x.multiples, x.price)) is not None:
        upd.update(multiples=None, multiples_reason=f"multipli: {r}")
    return x.model_copy(update=upd) if upd else x


def evaluate(x: DecisionInput) -> DecisionCard:
    x = screen_scale(x)
    reasons: list[str] = []
    method, values, other = choose_values(x.dcf, x.multiples)
    gap = None
    if x.dcf is not None and x.multiples is not None and x.dcf.base > 0 and x.multiples.base > 0:
        gap = round(abs(x.dcf.base / x.multiples.base - 1), 4)

    q_score = percentile(x.z_quality)
    q_level = quality_level(q_score, x.roic, x.wacc)
    q_reason = None
    if q_score is None:
        q_reason = "punteggio di qualita' non calcolabile (dati di bilancio insufficienti)"
    elif q_level == "bassa" and x.roic is not None and x.wacc is not None and x.roic < x.wacc:
        q_reason = f"ROIC {x.roic:.1%} sotto il WACC {x.wacc:.1%}: qualita' limitata a bassa"
    elif q_level is not None and x.roic is not None and x.wacc is not None:
        relative = quality_level(q_score, None, None)
        if q_level != relative:
            q_reason = (
                f"ROIC {x.roic:.1%} contro WACC {x.wacc:.1%}: qualita' {q_level} in assoluto "
                f"(nel confronto con il settore sarebbe {relative})"
            )
    quality = Pillar(score=q_score, level=q_level, reason=q_reason)
    p_score = percentile(x.z_price)
    price_p = Pillar(
        score=p_score,
        level=_level(p_score),
        reason=None if p_score is not None else "punteggio di prezzo non calcolabile",
    )
    r_score = percentile(x.z_risk)
    risk = Pillar(
        score=r_score,
        level=_risk_level(r_score),
        reason=None if r_score is not None else "punteggio di rischio non calcolabile",
    )
    c_score = percentile(x.z_context)
    context = Pillar(
        score=c_score,
        level=_level(c_score),
        reason="solo informativo, non entra nel giudizio",
    )

    conf = min(x.price_quality, x.statement_quality)
    conf_reasons = list(x.quality_notes)
    if gap is not None and gap > METHODS_GAP:
        conf *= CONF_PENALTY
        conf_reasons.append(f"DCF e multipli distano del {gap:.0%}")
    if values is not None and wide_range(values):
        conf *= CONF_PENALTY
        conf_reasons.append("scenario Bull oltre il doppio del Bear: stima molto incerta")
    if method is Method.MULTIPLES:
        conf *= CONF_PENALTY
        conf_reasons.append(
            "valore dai multipli dei concorrenti: " + (x.dcf_reason or "DCF non utilizzabile")
        )
    conf = round(conf, 4)

    margin = entry = dist = upside = None
    m_reasons: list[str] = []
    zone = None
    if values is None:
        reasons.append(
            "nessun valore di riferimento: "
            + "; ".join(r for r in (x.dcf_reason, x.multiples_reason) if r)
        )
    else:
        margin, m_reasons = margin_of_safety(q_level, values, gap)
        entry = values.base * (1 - margin)
        dist = x.price / entry - 1
        upside = values.base / x.price - 1
        zone = zone_of(x.price, values, entry)
    if q_level is None:
        reasons.append(q_reason or "qualita' non nota")
    if conf < CONF_MIN:
        reasons.append(f"confidenza {conf:.2f} sotto la minima {CONF_MIN:.2f}")
    if reasons or zone is None or q_level is None:
        judgment = NOT_EVALUABLE
    else:
        judgment = JUDGMENTS[q_level][_COLUMN[zone]]
    return DecisionCard(
        id=x.id,
        sector=x.sector,
        currency=x.currency,
        price=x.price,
        price_date=x.price_date,
        method=method,
        values=values,
        other_method_base=other,
        methods_gap=gap,
        method_notes=[r for r in (x.dcf_reason, x.multiples_reason) if r],
        quality=quality,
        price_pillar=price_p,
        risk=risk,
        context=context,
        margin_of_safety=margin,
        margin_reasons=m_reasons,
        entry_price=entry,
        distance_to_entry=dist,
        upside_to_base=upside,
        zone=zone,
        zone_label=ZONE_LABELS[zone] if zone else None,
        judgment=judgment,
        confidence=conf,
        confidence_level=confidence_level(conf),
        confidence_reasons=sorted(dict.fromkeys(conf_reasons)),
        compared_with=x.compared_with,
        facts=dict(x.facts),
        reasons=reasons,
    )
