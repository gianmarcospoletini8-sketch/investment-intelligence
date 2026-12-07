"""Riconciliazione dei prezzi tra due fonti (soluzione ai dati fragili, sezione del documento
di architettura). Nessuna fonte gratuita e' affidabile da sola: un prezzo e' accettato quando
due fonti concordano, segnalato come 'fonte singola' quando ne esiste una sola o quando le due
fonti non sono confrontabili, e messo in quarantena quando le fonti sono in disaccordo."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from iip.dal.models import (
    CorporateAction,
    CorporateActionKind,
    PriceAdjustment,
    PriceBar,
    Quarantined,
)

# Tolleranza relativa sulle chiusure: ipotesi 0,5% (docs/METHODOLOGY-dati.md).
DEFAULT_TOLERANCE = Decimal("0.005")


@dataclass
class ReconciliationReport:
    agreed: list[PriceBar] = field(default_factory=list)  # barre della fonte primaria
    single_source: list[PriceBar] = field(default_factory=list)
    not_comparable: int = 0  # giorni presenti in entrambe ma con rettifiche incompatibili
    quarantined: list[Quarantined] = field(default_factory=list)

    @property
    def coverage_agreed(self) -> float:
        total = len(self.agreed) + len(self.single_source) + len(self.quarantined)
        return len(self.agreed) / total if total else 0.0


def split_multipliers(
    a: PriceBar, b: PriceBar, splits: Iterable[CorporateAction]
) -> tuple[Decimal, Decimal] | None:
    """Moltiplicatori che portano le due chiusure sulla stessa base, o None se non si puo'.

    Stessa rettifica: si confrontano come sono. Una grezza e l'altra rettificata solo per
    split: la grezza si divide per il prodotto dei rapporti degli split successivi a quella
    data (es. Nvidia, split 10 per 1 nel 2024: 1.200 grezzi prima dello split = 120
    rettificati). Gli split annunciati da piu' fonti per lo stesso giorno contano una volta.
    """
    kinds = {a.adjustment, b.adjustment}
    if PriceAdjustment.UNKNOWN in kinds:
        return None
    if a.adjustment == b.adjustment:
        return Decimal(1), Decimal(1)
    if kinds != {PriceAdjustment.RAW, PriceAdjustment.SPLIT}:
        return None
    ratios: dict[date, Decimal] = {}
    for s in splits:
        if (
            s.kind is CorporateActionKind.SPLIT
            and s.instrument == a.instrument
            and s.ex_date > a.trade_date
            and s.value > 0
        ):
            ratios.setdefault(s.ex_date, s.value)
    cum = Decimal(1)
    for r in ratios.values():
        cum *= r
    raw_m = 1 / cum
    return (raw_m, Decimal(1)) if a.adjustment is PriceAdjustment.RAW else (Decimal(1), raw_m)


def comparable(a: PriceBar, b: PriceBar, splits: Iterable[CorporateAction]) -> bool:
    """Le due chiusure si possono portare sulla stessa base (vedi ``split_multipliers``)."""
    return split_multipliers(a, b, splits) is not None


def reconcile_closes(
    primary: Iterable[PriceBar],
    secondary: Iterable[PriceBar],
    now: datetime,
    tolerance: Decimal = DEFAULT_TOLERANCE,
    splits: Iterable[CorporateAction] = (),
) -> ReconciliationReport:
    """Confronta le chiusure delle due fonti, giorno per giorno.

    Le barre di valute diverse non sono confrontabili e finiscono in quarantena.
    """
    split_list = list(splits)
    sec: dict[tuple[str, date], PriceBar] = {(b.instrument, b.trade_date): b for b in secondary}
    report = ReconciliationReport()
    for bar in primary:
        other = sec.pop((bar.instrument, bar.trade_date), None)
        if other is None:
            report.single_source.append(bar)
            continue
        mult = split_multipliers(bar, other, split_list)
        if other.currency == bar.currency and mult is None:
            report.not_comparable += 1
            report.single_source.append(bar)
            continue
        reason = None
        if other.currency != bar.currency:
            reason = f"valute diverse: {bar.currency} contro {other.currency}"
        else:
            assert mult is not None
            mine, theirs = bar.close * mult[0], other.close * mult[1]
            diff = abs(mine - theirs) / mine
            if diff > tolerance:
                reason = (
                    f"chiusure discordanti: {bar.provenance.source_id}={bar.close}, "
                    f"{other.provenance.source_id}={other.close} (scarto {diff:.2%})"
                )
        if reason is None:
            report.agreed.append(bar)
        else:
            report.quarantined.append(
                Quarantined(
                    source_id=bar.provenance.source_id,
                    entity=f"{bar.instrument}@{bar.trade_date.isoformat()}",
                    reason=reason,
                    payload={
                        "primary": bar.model_dump(mode="json"),
                        "secondary": other.model_dump(mode="json"),
                    },
                    detected_at=now,
                )
            )
    # Giorni presenti solo nella fonte secondaria: non li promuoviamo automaticamente,
    # restano fonte singola.
    report.single_source.extend(sec.values())
    return report
