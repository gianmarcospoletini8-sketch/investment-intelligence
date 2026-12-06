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


def comparable(a: PriceBar, b: PriceBar, splits: Iterable[CorporateAction]) -> bool:
    """Due chiusure sono confrontabili se hanno la stessa rettifica, oppure se una e' grezza e
    l'altra rettificata solo per split e non ci sono split successivi a quella data (in quel
    caso i due valori coincidono per costruzione)."""
    kinds = {a.adjustment, b.adjustment}
    if PriceAdjustment.UNKNOWN in kinds:
        return False
    if a.adjustment == b.adjustment:
        return True
    if kinds == {PriceAdjustment.RAW, PriceAdjustment.SPLIT}:
        return not any(
            s.kind is CorporateActionKind.SPLIT
            and s.instrument == a.instrument
            and s.ex_date > a.trade_date
            for s in splits
        )
    return False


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
        if other.currency == bar.currency and not comparable(bar, other, split_list):
            report.not_comparable += 1
            report.single_source.append(bar)
            continue
        reason = None
        if other.currency != bar.currency:
            reason = f"valute diverse: {bar.currency} contro {other.currency}"
        else:
            diff = abs(bar.close - other.close) / bar.close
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
