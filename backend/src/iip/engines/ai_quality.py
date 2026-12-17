"""Controllo di qualita' prima di cambiare modello o formato dei testi AI (ADR 0059).
Funzioni pure.

Per ogni lavoro (commenti alle schede, report settimanale, notizie) si confronta la coppia
in uso (modello, versione delle istruzioni) con quella di riferimento, cioe' quella con
piu' testi in produzione. Misure: testi falliti (errore o rifiuto), quota di frasi tolte dal
validatore dei numeri, voto medio della prova alla cieca quando c'e'.

Esiti:
- ``approvato``: abbastanza testi e misure nei limiti;
- ``bocciato``: troppi testi falliti, troppe frasi tolte o voto molto piu' basso;
- ``da_provare``: troppo pochi testi della coppia nuova per giudicare;
- ``primo``: nessun riferimento e pochi testi, si parte senza confronto.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

from pydantic import BaseModel, ConfigDict

MODEL_VERSION = "1.0"
MIN_TEXTS = 10
MAX_FAILED = 0.10
MAX_REMOVED = 0.20  # frasi tolte dal validatore sul totale controllato
MAX_REMOVED_WORSE = 0.05  # peggioramento ammesso rispetto al riferimento
MAX_SCORE_DROP = 0.5  # voti della prova alla cieca (da 1 a 5)


class TextOutcome(BaseModel):
    """Un testo prodotto: chi l'ha scritto, con che istruzioni, com'e' andato."""

    model_config = ConfigDict(frozen=True)

    model: str
    prompt_version: str
    failed: bool
    checked: int = 0  # frasi controllate dal validatore
    removed: int = 0  # frasi tolte
    score: float | None = None  # voto della prova alla cieca
    production: bool = True  # False per i testi della prova


class PairStats(BaseModel):
    model: str
    prompt_version: str
    texts: int
    production_texts: int
    failed_share: float
    removed_share: float | None
    avg_score: float | None
    rated: int


class Verdict(BaseModel):
    state: str  # approvato / bocciato / da_provare / primo
    reasons: list[str]


def pair_stats(outcomes: Iterable[TextOutcome]) -> dict[tuple[str, str], PairStats]:
    groups: dict[tuple[str, str], list[TextOutcome]] = defaultdict(list)
    for o in outcomes:
        groups[(o.model, o.prompt_version)].append(o)
    out = {}
    for (model, version), rows in groups.items():
        checked = sum(o.checked for o in rows)
        scores = [o.score for o in rows if o.score is not None]
        out[(model, version)] = PairStats(
            model=model,
            prompt_version=version,
            texts=len(rows),
            production_texts=sum(1 for o in rows if o.production),
            failed_share=sum(1 for o in rows if o.failed) / len(rows),
            removed_share=sum(o.removed for o in rows) / checked if checked else None,
            avg_score=sum(scores) / len(scores) if scores else None,
            rated=len(scores),
        )
    return out


def reference(
    stats: dict[tuple[str, str], PairStats], candidate: tuple[str, str]
) -> PairStats | None:
    """La coppia con piu' testi in produzione, diversa da quella in uso."""
    others = [s for k, s in stats.items() if k != candidate and s.production_texts > 0]
    return max(others, key=lambda s: s.production_texts) if others else None


def verdict(cand: PairStats | None, ref: PairStats | None, min_texts: int = MIN_TEXTS) -> Verdict:
    n = cand.texts if cand else 0
    if cand is None or n < min_texts:
        state = "primo" if ref is None else "da_provare"
        return Verdict(state=state, reasons=[f"{n} testi su almeno {min_texts} per giudicare"])
    reasons: list[str] = []
    if cand.failed_share > MAX_FAILED:
        reasons.append(f"testi falliti {cand.failed_share:.0%} (massimo {MAX_FAILED:.0%})")
    if cand.removed_share is not None:
        if cand.removed_share > MAX_REMOVED:
            reasons.append(
                f"frasi tolte dal validatore {cand.removed_share:.0%} (massimo {MAX_REMOVED:.0%})"
            )
        elif (
            ref is not None
            and ref.removed_share is not None
            and cand.removed_share > ref.removed_share + MAX_REMOVED_WORSE
        ):
            reasons.append(
                f"frasi tolte {cand.removed_share:.0%} contro {ref.removed_share:.0%} "
                "del riferimento"
            )
    if (
        ref is not None
        and cand.avg_score is not None
        and ref.avg_score is not None
        and cand.avg_score < ref.avg_score - MAX_SCORE_DROP
    ):
        reasons.append(f"voto medio {cand.avg_score:.1f} contro {ref.avg_score:.1f}")
    if reasons:
        return Verdict(state="bocciato", reasons=reasons)
    return Verdict(state="approvato", reasons=[f"{n} testi nei limiti"])
