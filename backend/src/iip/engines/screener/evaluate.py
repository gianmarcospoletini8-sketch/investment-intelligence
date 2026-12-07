"""Applicazione di uno screen ai titoli di una data (ADR 0017).

Esiti per titolo:
- **passa**: ogni filtro e' valutabile e soddisfatto;
- **non passa**: almeno un filtro valutabile non e' soddisfatto (si dice quale e con che
  valore), anche se altri dati mancano;
- **non valutabile**: nessun filtro fallisce ma manca almeno un dato (si dice quale e
  perche'), oppure la confidenza e' sotto la minima dello screen. Questi titoli sono
  elencati, non scartati: uno screen non deve premiare chi pubblica meno dati.

Punteggi: per ogni punteggio (qualita', convenienza, momentum, bassa volatilita',
crescita) le componenti grezze diventano z-score nel settore o nell'universo
(``engines.quant.factors.cross_sectional_scores``) e la loro media e' il punteggio. Il
composito e' la media pesata con i pesi dello screen; qualita' dell'azienda e
convenienza del prezzo restano due colonne distinte.

Confidenza della riga (0-1): il minimo tra la qualita' dei dati usati dai filtri e dai
punteggi con peso; ogni dato porta i propri motivi di riduzione.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from iip.engines.quant.factors import ScoreRow, cross_sectional_scores
from iip.engines.screener.spec import FIELDS, SCORES, ScreenSpec

# Da quali dati dipende ciascun punteggio (per la confidenza della riga).
SCORE_DATA = {
    "qualita": ("bilancio",),
    "crescita": ("bilancio",),
    "convenienza": ("bilancio", "prezzi"),
    "momentum": ("prezzi",),
    "bassa_volatilita": ("prezzi",),
}
# Componenti di ciascun punteggio, tutte "piu' alto = meglio".
SCORE_COMPONENTS = {
    "qualita": ("roic", "stabilita_margini", "leva_inversa"),
    "convenienza": ("rendimento_utili", "rendimento_fcf", "sconto_dcf", "utili_vs_storia"),
    "momentum": ("momentum_12_1",),
    "bassa_volatilita": ("volatilita_inversa",),
    "crescita": ("crescita_ricavi",),
}


class FieldValue(BaseModel):
    model_config = ConfigDict(frozen=True)

    value: float | None
    reason: str | None = None  # perche' manca
    quality: float = 1.0
    notes: tuple[str, ...] = ()  # perche' la qualita' e' ridotta


class Snapshot(BaseModel):
    """Cio' che si sapeva di un titolo alla data dello screen."""

    model_config = ConfigDict(frozen=True)

    id: str
    sector: str | None = None
    fields: dict[str, FieldValue] = Field(default_factory=dict)
    components: dict[str, float | None] = Field(default_factory=dict)  # vedi SCORE_COMPONENTS
    data_quality: dict[str, FieldValue] = Field(default_factory=dict)  # "prezzi", "bilancio"
    warnings: tuple[str, ...] = ()


class RowState(StrEnum):
    PASSES = "passa"
    FAILS = "non_passa"
    UNKNOWN = "non_valutabile"


class ScreenRow(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    sector: str | None
    state: RowState
    failed: list[str]  # filtri non soddisfatti, con il valore del titolo
    missing: list[str]  # dati mancanti, con il motivo
    confidence: float
    confidence_reasons: list[str]
    scores: dict[str, float | None]
    composite: float | None
    compared_with: str
    values: dict[str, float | None]  # valori dei campi dei filtri
    rank: int | None = None
    warnings: list[str] = Field(default_factory=list)


class ScreenResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    weights: dict[str, float]
    filters: list[str]
    passed: list[ScreenRow]  # in ordine di punteggio composito, al massimo il limite
    not_evaluable: list[ScreenRow]
    failed: list[ScreenRow]
    truncated: int  # titoli che passano oltre il limite di risultati


def compute_scores(
    snaps: Sequence[Snapshot], weights: dict[str, float]
) -> tuple[dict[str, dict[str, float | None]], dict[str, float | None], dict[str, str]]:
    """Punteggi per titolo, composito pesato e gruppo di confronto."""
    scores: dict[str, dict[str, float | None]] = {s.id: {} for s in snaps}
    compared: dict[str, str] = {}
    for name in SCORES:
        comps = SCORE_COMPONENTS[name]
        rows = [
            ScoreRow(id=s.id, group=s.sector, raw={c: s.components.get(c) for c in comps})
            for s in snaps
        ]
        out = cross_sectional_scores(rows, dict.fromkeys(comps, 1.0)) if rows else []
        for r in out:
            scores[r.id][name] = r.composite
            compared.setdefault(r.id, r.compared_with)
    composite: dict[str, float | None] = {}
    for sid, sc in scores.items():
        avail = {k: w for k, w in weights.items() if sc.get(k) is not None}
        if sum(avail.values()) <= 0.5 * sum(weights.values()):
            composite[sid] = None
            continue
        composite[sid] = sum(w * (sc[k] or 0.0) for k, w in avail.items()) / sum(avail.values())
    return scores, composite, compared


def evaluate(spec: ScreenSpec, snaps: Sequence[Snapshot]) -> ScreenResult:
    scores, composite, compared = compute_scores(snaps, spec.pesi)
    rows: list[ScreenRow] = []
    for s in snaps:
        fields = dict(s.fields)
        for name in SCORES:
            v = scores[s.id].get(name)
            fields[f"punteggio_{name}"] = FieldValue(
                value=v, reason=None if v is not None else "dati insufficienti per il punteggio"
            )
        c = composite[s.id]
        fields["punteggio_composito"] = FieldValue(
            value=c, reason=None if c is not None else "manca oltre meta' del peso dei punteggi"
        )
        failed: list[str] = []
        missing_by_reason: dict[str, list[str]] = {}
        used: list[FieldValue] = []
        values: dict[str, float | None] = {}
        for f in spec.filtri:
            fv = fields.get(f.campo) or FieldValue(value=None, reason="non calcolato")
            values[f.campo] = fv.value
            if fv.value is None:
                missing_by_reason.setdefault(fv.reason or "non disponibile", []).append(f.campo)
                continue
            used.append(fv)
            if not f.test(fv.value):
                failed.append(f"{f.describe()} (valore {_show(f.campo, fv.value)})")
        for name, w in spec.pesi.items():
            if w > 0:
                for d in SCORE_DATA[name]:
                    if d in s.data_quality:
                        used.append(s.data_quality[d])
        # stesso motivo per piu' campi (es. niente bilanci): una sola riga
        missing = [f"{', '.join(c)}: {why}" for why, c in missing_by_reason.items()]
        conf = min((u.quality for u in used), default=1.0)
        reasons = sorted({n for u in used if u.quality < 1 for n in u.notes})
        state = RowState.FAILS if failed else RowState.UNKNOWN if missing else RowState.PASSES
        if state is RowState.PASSES and conf < spec.confidenza_minima:
            state = RowState.UNKNOWN
            missing.append(f"confidenza {conf:.2f} sotto la minima {spec.confidenza_minima:.2f}")
        rows.append(
            ScreenRow(
                id=s.id,
                sector=s.sector,
                state=state,
                failed=failed,
                missing=missing,
                confidence=round(conf, 4),
                confidence_reasons=reasons,
                scores=scores[s.id],
                composite=c,
                compared_with=compared.get(s.id, ""),
                values=values,
                warnings=list(s.warnings),
            )
        )
    passed = sorted(
        (r for r in rows if r.state is RowState.PASSES),
        key=lambda r: (r.composite is None, -(r.composite or 0.0), r.id),
    )
    ranked = [r.model_copy(update={"rank": i + 1}) for i, r in enumerate(passed)]
    return ScreenResult(
        name=spec.nome,
        weights=spec.pesi,
        filters=[f.describe() for f in spec.filtri],
        passed=ranked[: spec.massimo_risultati],
        not_evaluable=sorted((r for r in rows if r.state is RowState.UNKNOWN), key=lambda r: r.id),
        failed=sorted((r for r in rows if r.state is RowState.FAILS), key=lambda r: r.id),
        truncated=max(0, len(ranked) - spec.massimo_risultati),
    )


def _show(field: str, v: float) -> str:
    kind = FIELDS[field].kind.value
    if kind == "percentuale":
        return f"{v * 100:.1f}%"
    if kind == "euro":
        return f"{v / 1e9:.2f} mld EUR" if abs(v) >= 1e9 else f"{v / 1e6:.1f} mln EUR"
    return f"{v:.2f}"
