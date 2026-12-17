"""Scrittura (solo aggiunta) e lettura "as of" dei dati nel database."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, aliased

from iip.core.periods import Period, PeriodType
from iip.core.provenance import Nature, Provenance, SourceTier, check_nature_against_tier
from iip.core.units import Unit, UnitKind
from iip.dal.adapters.sec_insider import InsiderTrade
from iip.dal.adapters.sec_pay import PayResult
from iip.dal.adapters.sec_profile import CompanyProfile
from iip.dal.adapters.sec_risks import RiskSection
from iip.dal.contracts import ProviderInfo
from iip.dal.models import (
    CorporateAction,
    CorporateActionKind,
    Fact,
    PriceAdjustment,
    PriceBar,
    Quarantined,
)
from iip.dal.news import EarningsDate, NewsItem, NewsKind
from iip.dal.segments import SegmentResult
from iip.dal.universe import ListingEvent, ListingEventType
from iip.db.schema import (
    AiAnalysisRow,
    AiBatchRow,
    AiCommentRow,
    AiRatingRow,
    AiTrialRow,
    AlertLogRow,
    BuyCheckRow,
    CalcRun,
    CompanyProfileRow,
    CorporateActionRow,
    DataSource,
    DecisionSnapshotRow,
    EarningsDateRow,
    EntryTargetRow,
    FactRow,
    InsiderQuarterRow,
    InsiderTradeRow,
    JournalEntryRow,
    ListingEventRow,
    NewsItemRow,
    NewsLabelRow,
    PaperOrderRow,
    PayFactRow,
    PayFilingRow,
    PriceBarRow,
    QuarantineRow,
    RiskSectionRow,
    SegmentFactRow,
    SegmentFilingRow,
    WeeklyReportRow,
    WeeklyReportSentRow,
)

# PostgreSQL accetta al massimo 65535 parametri per istruzione: si inserisce a blocchi.
CHUNK_ROWS = 1000


def _chunks(rows: list[dict[str, Any]], size: int = CHUNK_ROWS) -> Iterable[list[dict[str, Any]]]:
    for i in range(0, len(rows), size):
        yield rows[i : i + size]


class Repository:
    def __init__(self, session: Session):
        self.s = session
        self._tiers: dict[str, ProviderInfo] = {}

    def upsert_source(self, info: ProviderInfo) -> None:
        stmt = insert(DataSource).values(
            id=info.source_id,
            name=info.name,
            tier=info.tier.value,
            license=info.license.value,
            homepage=info.homepage,
            notes=info.notes,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[DataSource.id],
            set_={
                "name": stmt.excluded.name,
                "tier": stmt.excluded.tier,
                "license": stmt.excluded.license,
                "homepage": stmt.excluded.homepage,
                "notes": stmt.excluded.notes,
            },
        )
        self.s.execute(stmt)
        self._tiers[info.source_id] = info

    def _insert_new(self, table: Any, rows: list[dict[str, Any]]) -> int:
        """Inserisce a blocchi ignorando le righe gia' presenti; restituisce quante sono nuove."""
        added = 0
        for chunk in _chunks(rows):
            stmt = insert(table).values(chunk).on_conflict_do_nothing().returning(table.id)
            added += len(self.s.execute(stmt).all())
        return added

    def bar_date_range(
        self, instrument: str, source_id: str | None = None
    ) -> tuple[date | None, date | None]:
        """Primo e ultimo giorno di borsa salvati per lo strumento, da qualunque fonte o da
        una sola (``source_id``)."""
        stmt = select(func.min(PriceBarRow.trade_date), func.max(PriceBarRow.trade_date)).where(
            PriceBarRow.instrument == instrument
        )
        if source_id is not None:
            stmt = stmt.where(PriceBarRow.source_id == source_id)
        first, last = self.s.execute(stmt).one()
        return first, last

    def last_bar_dates(self) -> dict[str, date]:
        """Ultimo giorno di borsa salvato per ogni strumento del database, da qualunque fonte."""
        stmt = select(PriceBarRow.instrument, func.max(PriceBarRow.trade_date)).group_by(
            PriceBarRow.instrument
        )
        return {iid: last for iid, last in self.s.execute(stmt).all()}

    def source_bars_since(self, instrument: str, source_id: str, start: date) -> list[PriceBar]:
        """Ultima versione salvata di ogni giorno della fonte da ``start`` in poi, archivio
        'unchecked' compreso: serve a confermare i prezzi senza riscaricarli (ADR 0018)."""
        sql = text(
            """
            SELECT DISTINCT ON (trade_date)
                   instrument, trade_date, open, high, low, close, volume, currency, nature,
                   source_id, source_ref, known_at, retrieved_at, adjustment
              FROM price_bar
             WHERE instrument = :instrument AND source_id = :source AND trade_date >= :start
             ORDER BY trade_date, known_at DESC
            """
        )
        params = {"instrument": instrument, "source": source_id, "start": start}
        return [_bar(r) for r in self.s.execute(sql, params)]

    def latest_bars_with_status(
        self, instrument: str, source_id: str, days: Iterable[date]
    ) -> dict[date, tuple[PriceBar, str]]:
        """Per i giorni indicati, l'ultima versione salvata della fonte con il suo esito del
        confronto ('agreed', 'single_source', 'disputed'; l'archivio 'unchecked' escluso).
        Serve a confermare a posteriori i prezzi gia' salvati quando arriva una seconda
        fonte (ADR 0018)."""
        wanted = sorted(set(days))
        if not wanted:
            return {}
        sql = text(
            """
            SELECT DISTINCT ON (trade_date)
                   instrument, trade_date, open, high, low, close, volume, currency, nature,
                   source_id, source_ref, known_at, retrieved_at, adjustment, reconciliation
              FROM price_bar
             WHERE instrument = :instrument AND source_id = :source
               AND trade_date = ANY(:days) AND reconciliation <> 'unchecked'
             ORDER BY trade_date, known_at DESC
            """
        )
        params = {"instrument": instrument, "source": source_id, "days": wanted}
        return {r.trade_date: (_bar(r), r.reconciliation) for r in self.s.execute(sql, params)}

    def subject_period_range(self, subject: str) -> tuple[date | None, date | None]:
        """Fine del periodo piu' vecchio e piu' recente tra i fatti salvati del soggetto."""
        stmt = select(func.min(FactRow.period_end), func.max(FactRow.period_end)).where(
            FactRow.subject == subject
        )
        first, last = self.s.execute(stmt).one()
        return first, last

    def fact_end_range(self, subject: str, metric: str) -> tuple[date | None, date | None]:
        """Fine del primo e dell'ultimo periodo salvati per una serie di fatti."""
        stmt = select(func.min(FactRow.period_end), func.max(FactRow.period_end)).where(
            FactRow.subject == subject, FactRow.metric == metric
        )
        first, last = self.s.execute(stmt).one()
        return first, last

    def _check_tier(self, source_id: str, nature: Nature) -> None:
        info = self._tiers.get(source_id)
        if info is None:
            raise ValueError(f"fonte {source_id} non registrata: chiamare upsert_source prima")
        check_nature_against_tier(nature, info.tier)

    def add_facts(self, facts: Iterable[Fact], quality: dict[int, float] | None = None) -> int:
        """Aggiunge fatti; quelli gia' presenti (stessa versione) vengono ignorati."""
        rows = []
        for i, f in enumerate(facts):
            p = f.provenance
            self._check_tier(p.source_id, p.nature)
            rows.append(
                dict(
                    subject=f.subject,
                    metric=f.metric,
                    value=f.value,
                    unit_kind=f.unit.kind.value,
                    unit_label=f.unit.label,
                    unit_scale=f.unit.scale,
                    currency=f.unit.currency,
                    period_type=f.period.type.value,
                    period_start=f.period.start,
                    period_end=f.period.end,
                    nature=p.nature.value,
                    source_id=p.source_id,
                    source_ref=p.source_ref,
                    known_at=p.known_at,
                    known_at_is_estimated=p.known_at_is_estimated,
                    retrieved_at=p.retrieved_at,
                    quality=(quality or {}).get(i),
                )
            )
        return self._insert_new(FactRow, rows)

    def add_bars(self, bars: Iterable[PriceBar], reconciliation: str) -> int:
        rows = []
        for b in bars:
            p = b.provenance
            self._check_tier(p.source_id, p.nature)
            rows.append(
                dict(
                    instrument=b.instrument,
                    trade_date=b.trade_date,
                    open=b.open,
                    high=b.high,
                    low=b.low,
                    close=b.close,
                    volume=b.volume,
                    currency=b.currency,
                    nature=p.nature.value,
                    source_id=p.source_id,
                    source_ref=p.source_ref,
                    known_at=p.known_at,
                    retrieved_at=p.retrieved_at,
                    reconciliation=reconciliation,
                    adjustment=b.adjustment.value,
                )
            )
        return self._insert_new(PriceBarRow, rows)

    def add_actions(self, actions: Iterable[CorporateAction]) -> int:
        rows = [
            dict(
                instrument=a.instrument,
                ex_date=a.ex_date,
                kind=a.kind.value,
                value=a.value,
                currency=a.currency,
                source_id=a.provenance.source_id,
                known_at=a.provenance.known_at,
                retrieved_at=a.provenance.retrieved_at,
            )
            for a in actions
        ]
        return self._insert_new(CorporateActionRow, rows)

    def quarantine(self, items: Iterable[Quarantined]) -> int:
        rows = [q.model_dump() for q in items]
        for chunk in _chunks(rows):
            self.s.execute(insert(QuarantineRow).values(chunk))
        return len(rows)

    def open_quarantine(self) -> list[QuarantineRow]:
        """Righe in quarantena non decise, tolte quelle gia' decise un'altra volta (stessa
        fonte, entita' e motivo: le fonti scaricate per intero le ripropongono ogni notte)."""
        older = aliased(QuarantineRow)
        decided = (
            select(older.id)
            .where(
                older.source_id == QuarantineRow.source_id,
                older.entity == QuarantineRow.entity,
                older.reason == QuarantineRow.reason,
                older.resolved_at.is_not(None),
            )
            .exists()
        )
        q = (
            select(QuarantineRow)
            .where(QuarantineRow.resolved_at.is_(None), ~decided)
            .order_by(QuarantineRow.detected_at, QuarantineRow.id)
        )
        return list(self.s.scalars(q))

    def resolve_quarantine(self, ids: list[int], resolution: str, at: datetime) -> int:
        """Segna le righe come decise (l'unico cambiamento ammesso sulla quarantena)."""
        if not ids:
            return 0
        res = self.s.execute(
            update(QuarantineRow)
            .where(QuarantineRow.id.in_(ids), QuarantineRow.resolved_at.is_(None))
            .values(resolved_at=at, resolution=resolution)
        )
        return int(res.rowcount or 0)  # type: ignore[attr-defined]

    def add_listing_events(self, events: Iterable[ListingEvent]) -> int:
        rows = []
        for e in events:
            p = e.provenance
            self._check_tier(p.source_id, p.nature)
            rows.append(
                dict(
                    instrument=e.instrument,
                    venue=e.venue,
                    event_type=e.event_type.value,
                    event_date=e.event_date,
                    ticker=e.ticker,
                    source_id=p.source_id,
                    source_ref=p.source_ref,
                    nature=p.nature.value,
                    known_at=p.known_at,
                    known_at_is_estimated=p.known_at_is_estimated,
                    retrieved_at=p.retrieved_at,
                )
            )
        return self._insert_new(ListingEventRow, rows)

    def add_news(self, items: Iterable[NewsItem]) -> int:
        """Aggiunge notizie (ADR 0035); quelle gia' salvate (stessa fonte e stesso
        identificativo per lo stesso titolo) vengono ignorate. Restituisce quante sono nuove."""
        rows = []
        seen: set[tuple[str, str, str]] = set()
        for n in items:
            p = n.provenance
            self._check_tier(p.source_id, p.nature)
            key = (n.instrument, p.source_id, p.source_ref or "")
            if key in seen:  # la stessa notizia due volte nella stessa risposta
                continue
            seen.add(key)
            rows.append(
                dict(
                    instrument=n.instrument,
                    kind=n.kind.value,
                    published_at=n.published_at,
                    headline=n.headline,
                    summary=n.summary,
                    url=n.url,
                    publisher=n.publisher,
                    categories=list(n.categories),
                    source_id=p.source_id,
                    source_ref=p.source_ref,
                    nature=p.nature.value,
                    known_at=p.known_at,
                    known_at_is_estimated=p.known_at_is_estimated,
                    retrieved_at=p.retrieved_at,
                )
            )
        return self._insert_new(NewsItemRow, rows)

    def news_items(
        self,
        instrument: str,
        as_of: datetime,
        since: datetime | None = None,
        limit: int | None = None,
    ) -> list[NewsItem]:
        """Notizie del titolo note entro ``as_of`` (e pubblicate da ``since``), dalla piu'
        recente."""
        if as_of.tzinfo is None:
            raise ValueError("as_of deve avere un fuso orario")
        q = (
            select(NewsItemRow)
            .where(NewsItemRow.instrument == instrument, NewsItemRow.known_at <= as_of)
            .order_by(NewsItemRow.published_at.desc(), NewsItemRow.id)
        )
        if since is not None:
            q = q.where(NewsItemRow.published_at >= since)
        if limit is not None:
            q = q.limit(limit)
        return [_news(r) for r in self.s.scalars(q)]

    def news_last_published(self, instrument: str, source_id: str) -> datetime | None:
        stmt = select(func.max(NewsItemRow.published_at)).where(
            NewsItemRow.instrument == instrument, NewsItemRow.source_id == source_id
        )
        return self.s.execute(stmt).scalar()

    def news_counts(self) -> dict[str, dict[str, Any]]:
        """Per titolo e fonte: quante notizie, la prima e l'ultima."""
        stmt = select(
            NewsItemRow.instrument,
            NewsItemRow.source_id,
            func.count(),
            func.min(NewsItemRow.published_at),
            func.max(NewsItemRow.published_at),
        ).group_by(NewsItemRow.instrument, NewsItemRow.source_id)
        out: dict[str, dict[str, Any]] = {}
        for inst, src, n, first, last in self.s.execute(stmt):
            out.setdefault(inst, {})[src] = {"notizie": n, "prima": first, "ultima": last}
        return out

    # --- date dei prossimi risultati (ADR 0052) -----------------------------------------

    def add_earnings_dates(self, items: Iterable[EarningsDate]) -> int:
        rows = []
        for e in items:
            p = e.provenance
            self._check_tier(p.source_id, p.nature)
            rows.append(
                dict(
                    instrument=e.instrument,
                    report_date=e.report_date,
                    hour=e.hour,
                    fiscal_year=e.fiscal_year,
                    fiscal_quarter=e.fiscal_quarter,
                    eps_estimate=e.eps_estimate,
                    source_id=p.source_id,
                    source_ref=p.source_ref,
                    nature=p.nature.value,
                    known_at=p.known_at,
                    retrieved_at=p.retrieved_at,
                    retrieved_on=p.retrieved_at.date(),
                )
            )
        return self._insert_new(EarningsDateRow, rows)

    def add_segments(self, res: SegmentResult) -> dict[str, int]:
        """Segmenti di bilancio (ADR 0069): fatti e bilanci letti; i doppioni si ignorano."""

        def prov(p: Provenance) -> dict[str, Any]:
            self._check_tier(p.source_id, p.nature)
            return dict(
                source_id=p.source_id,
                source_ref=p.source_ref or "",
                nature=p.nature.value,
                known_at=p.known_at,
                known_at_is_estimated=p.known_at_is_estimated,
                retrieved_at=p.retrieved_at,
            )

        facts = [
            dict(
                subject=f.subject,
                accession=f.accession,
                axis=f.axis,
                member=f.member,
                concept=f.concept,
                period_start=f.period_start,
                period_end=f.period_end,
                value=f.value,
                currency=f.currency,
            )
            | prov(f.provenance)
            for f in res.facts
        ]
        filings = [
            dict(
                subject=g.subject,
                accession=g.accession,
                form=g.form,
                report_date=g.report_date,
                facts=g.facts,
                note=g.note,
            )
            | prov(g.provenance)
            for g in res.filings
        ]
        out = {"fatti": self._insert_new(SegmentFactRow, facts)}
        out["bilanci"] = self._insert_new(SegmentFilingRow, filings)
        if res.quarantined:
            out["scartati"] = self.quarantine(res.quarantined)
        return out

    def add_profiles(self, items: Iterable[CompanyProfile]) -> int:
        """Anagrafiche SEC (ADR 0073): una riga per societa' e giorno di scarico."""
        rows = []
        for c in items:
            self._check_tier(c.source_id, Nature.OFFICIAL)
            rows.append(
                dict(
                    subject=c.subject,
                    name=c.name,
                    sic=c.sic,
                    sic_description=c.sic_description,
                    source_id=c.source_id,
                    nature=Nature.OFFICIAL.value,
                    known_at=c.retrieved_at,
                    retrieved_at=c.retrieved_at,
                    retrieved_on=c.retrieved_at.date(),
                )
            )
        return self._insert_new(CompanyProfileRow, rows)

    def profiles(self, as_of: datetime) -> dict[str, CompanyProfileRow]:
        """Per societa', l'anagrafica piu' recente nota entro ``as_of``."""
        q = (
            select(CompanyProfileRow)
            .where(CompanyProfileRow.known_at <= as_of)
            .order_by(CompanyProfileRow.retrieved_at)
        )
        return {r.subject: r for r in self.s.scalars(q)}

    def add_pay(
        self, subject: str, accession: str, res: PayResult, known: datetime, retrieved: datetime
    ) -> int:
        """Compensi contro risultati di una delega (ADR 0074); restituisce i fatti nuovi."""
        facts = []
        for f in res.facts:
            p = f.provenance
            self._check_tier(p.source_id, p.nature)
            facts.append(
                dict(
                    subject=f.subject,
                    accession=f.accession,
                    concept=f.concept,
                    period_end=f.period_end,
                    value=f.value,
                    source_id=p.source_id,
                    source_ref=p.source_ref or "",
                    nature=p.nature.value,
                    known_at=p.known_at,
                    known_at_is_estimated=p.known_at_is_estimated,
                    retrieved_at=p.retrieved_at,
                )
            )
        added = self._insert_new(PayFactRow, facts)
        self._insert_new(
            PayFilingRow,
            [
                dict(
                    subject=subject, accession=accession, facts=len(res.facts), note=res.note,
                    source_id="sec_pay", known_at=known, retrieved_at=retrieved,
                )
            ],
        )  # fmt: skip
        return added

    def pay_accessions(self, subject: str) -> set[str]:
        stmt = select(PayFilingRow.accession).where(PayFilingRow.subject == subject)
        return set(self.s.scalars(stmt))

    def pay_facts(self, subject: str, as_of: datetime) -> list[PayFactRow]:
        q = (
            select(PayFactRow)
            .where(PayFactRow.subject == subject, PayFactRow.known_at <= as_of)
            .order_by(PayFactRow.known_at, PayFactRow.id)
        )
        return list(self.s.scalars(q))

    def add_insider(
        self, year: int, quarter: int, ciks: int, trades: list[InsiderTrade], at: datetime
    ) -> int:
        """Operazioni insider di un trimestre (ADR 0125); restituisce quante sono nuove."""
        self._check_tier("sec_insider", Nature.OFFICIAL)
        rows = [{**t.model_dump(), "source_id": "sec_insider"} for t in trades if t.row_key]
        added = self._insert_new(InsiderTradeRow, rows)
        self.s.add(
            InsiderQuarterRow(
                year=year, quarter=quarter, ciks=ciks, trades=len(rows), retrieved_at=at
            )
        )
        return added

    def insider_quarters(self) -> set[tuple[int, int]]:
        return {(r.year, r.quarter) for r in self.s.scalars(select(InsiderQuarterRow))}

    def insider_trades(
        self, issuer_cik: str, since: date, as_of: datetime
    ) -> list[InsiderTradeRow]:
        q = (
            select(InsiderTradeRow)
            .where(
                InsiderTradeRow.issuer_cik == issuer_cik,
                InsiderTradeRow.trans_date >= since,
                InsiderTradeRow.known_at <= as_of,
            )
            .order_by(InsiderTradeRow.trans_date.desc(), InsiderTradeRow.id)
        )
        return list(self.s.scalars(q))

    def add_risk_section(self, sec: RiskSection) -> int:
        """Sezione dei rischi di un 10-K (ADR 0072); gia' salvata = ignorata."""
        p = sec.provenance
        self._check_tier(p.source_id, p.nature)
        row = dict(
            subject=sec.subject,
            accession=sec.accession,
            report_date=sec.report_date,
            paragraphs=list(sec.paragraphs),
            words=sec.words,
            note=sec.note,
            source_id=p.source_id,
            source_ref=p.source_ref or "",
            nature=p.nature.value,
            known_at=p.known_at,
            known_at_is_estimated=p.known_at_is_estimated,
            retrieved_at=p.retrieved_at,
        )
        return self._insert_new(RiskSectionRow, [row])

    def risk_accessions(self, subject: str) -> set[str]:
        stmt = select(RiskSectionRow.accession).where(RiskSectionRow.subject == subject)
        return set(self.s.scalars(stmt))

    def risk_sections(self, subject: str, as_of: datetime, limit: int = 2) -> list[RiskSectionRow]:
        """Le sezioni con paragrafi note entro ``as_of``, dalla piu' recente."""
        q = (
            select(RiskSectionRow)
            .where(
                RiskSectionRow.subject == subject,
                RiskSectionRow.known_at <= as_of,
                RiskSectionRow.words > 0,
            )
            .order_by(RiskSectionRow.known_at.desc(), RiskSectionRow.id.desc())
            .limit(limit)
        )
        return list(self.s.scalars(q))

    def segment_accessions(self, subject: str) -> set[str]:
        stmt = select(SegmentFilingRow.accession).where(SegmentFilingRow.subject == subject)
        return set(self.s.scalars(stmt))

    def segment_facts(self, subject: str, as_of: datetime) -> list[SegmentFactRow]:
        """Fatti di segmento noti entro ``as_of``, dal deposito piu' vecchio al piu' recente."""
        if as_of.tzinfo is None:
            raise ValueError("as_of deve avere un fuso orario")
        q = (
            select(SegmentFactRow)
            .where(SegmentFactRow.subject == subject, SegmentFactRow.known_at <= as_of)
            .order_by(SegmentFactRow.known_at, SegmentFactRow.id)
        )
        return list(self.s.scalars(q))

    def earnings_dates(self, as_of: datetime) -> dict[str, list[EarningsDateRow]]:
        """Per titolo, le date dell'ultimo scarico noto entro ``as_of`` (in ordine). Un titolo
        assente dall'ultimo scarico non ha date: quelle vecchie potrebbero essere state spostate."""
        q = (
            select(EarningsDateRow)
            .where(EarningsDateRow.known_at <= as_of)
            .order_by(EarningsDateRow.retrieved_on, EarningsDateRow.report_date)
        )
        last: dict[str, date] = {}
        out: dict[str, list[EarningsDateRow]] = {}
        for r in self.s.scalars(q):
            if last.get(r.instrument) != r.retrieved_on:
                last[r.instrument] = r.retrieved_on
                out[r.instrument] = []
            out[r.instrument].append(r)
        newest = max(last.values(), default=None)
        return {k: v for k, v in out.items() if last[k] == newest}

    # --- classificazione AI delle notizie (ADR 0038) ----------------------------------

    def save_news_labels(self, rows: list[NewsLabelRow]) -> int:
        self.s.add_all(rows)
        self.s.flush()
        return len(rows)

    def news_labels(
        self, instrument: str, as_of: datetime | None = None
    ) -> dict[tuple[str, str], NewsLabelRow]:
        """Classificazione piu' recente di ogni notizia del titolo, per (fonte, id)."""
        q = (
            select(NewsLabelRow)
            .where(NewsLabelRow.instrument == instrument)
            .order_by(NewsLabelRow.id)
        )
        if as_of is not None:
            q = q.where(NewsLabelRow.created_at <= as_of)
        return {(r.source_id, r.source_ref): r for r in self.s.scalars(q)}

    def news_batches_pending(self) -> list[AiBatchRow]:
        """Invii in blocco di notizie di cui non e' ancora registrato nessun esito."""
        done = select(NewsLabelRow.batch_id).where(NewsLabelRow.batch_id.is_not(None))
        q = (
            select(AiBatchRow)
            .where(AiBatchRow.kind == "notizie", AiBatchRow.id.not_in(done))
            .order_by(AiBatchRow.id)
        )
        return list(self.s.scalars(q))

    def news_label_counts(self, start: datetime) -> dict[str, Any]:
        """Notizie classificate da ``start``, per esito, e costo."""
        stmt = (
            select(NewsLabelRow.status, func.count(), func.sum(NewsLabelRow.cost_usd))
            .where(NewsLabelRow.created_at >= start)
            .group_by(NewsLabelRow.status)
        )
        by: dict[str, int] = {}
        cost = Decimal(0)
        for status, n, c in self.s.execute(stmt):
            by[status] = n
            cost += Decimal(c or 0)
        return {"per_esito": by, "costo_usd": cost}

    def listing_events_known_at(self, as_of: datetime) -> list[ListingEvent]:
        """Eventi di quotazione noti a ``as_of``, da passare a ``universe.universe_as_of``."""
        if as_of.tzinfo is None:
            raise ValueError("as_of deve avere un fuso orario")
        rows = self.s.query(ListingEventRow).filter(ListingEventRow.known_at <= as_of)
        return [
            ListingEvent(
                instrument=r.instrument,
                venue=r.venue,
                event_type=ListingEventType(r.event_type),
                event_date=r.event_date,
                ticker=r.ticker,
                provenance=Provenance(
                    source_id=r.source_id,
                    source_ref=r.source_ref,
                    nature=Nature(r.nature),
                    known_at=r.known_at,
                    known_at_is_estimated=r.known_at_is_estimated,
                    retrieved_at=r.retrieved_at,
                ),
            )
            for r in rows
        ]

    def facts_as_of(self, subject: str, metric: str, as_of: datetime) -> list[dict[str, object]]:
        """Ultima versione nota a ``as_of`` per ogni periodo, unita' e fonte."""
        if as_of.tzinfo is None:
            raise ValueError("as_of deve avere un fuso orario")
        sql = text(
            """
            SELECT DISTINCT ON (period_type, period_start, period_end, unit_label, source_id)
                   subject, metric, value, unit_kind, unit_label, unit_scale, currency,
                   period_type, period_start, period_end, nature, source_id, source_ref,
                   known_at, known_at_is_estimated, retrieved_at, quality
              FROM fact
             WHERE subject = :subject AND metric = :metric AND known_at <= :as_of
             ORDER BY period_type, period_start, period_end, unit_label, source_id,
                      known_at DESC
            """
        )
        rows = self.s.execute(sql, {"subject": subject, "metric": metric, "as_of": as_of})
        return [dict(r._mapping) for r in rows]

    def fact_versions(self, subject: str, metric: str) -> list[tuple[date, float, datetime]]:
        """Tutte le versioni di una grandezza: (fine periodo, valore, nota da), per
        ricostruire cosa si sapeva a ogni data senza una query per data (ADR 0041)."""
        sql = text(
            """
            SELECT period_end, value, known_at FROM fact
             WHERE subject = :subject AND metric = :metric
             ORDER BY period_end, known_at
            """
        )
        rows = self.s.execute(sql, {"subject": subject, "metric": metric})
        return [(r.period_end, float(r.value), r.known_at) for r in rows]

    def subject_facts_as_of(
        self, subject: str, metrics: Iterable[str], as_of: datetime
    ) -> list[Fact]:
        """Per un soggetto, l'ultima versione nota a ``as_of`` di ogni grandezza indicata,
        per ogni periodo, unita' e fonte. E' l'ingresso dei motori di calcolo."""
        if as_of.tzinfo is None:
            raise ValueError("as_of deve avere un fuso orario")
        sql = text(
            """
            SELECT DISTINCT ON (metric, period_type, period_start, period_end, unit_label,
                                source_id)
                   subject, metric, value, unit_kind, unit_label, unit_scale, currency,
                   period_type, period_start, period_end, nature, source_id, source_ref,
                   known_at, known_at_is_estimated, retrieved_at
              FROM fact
             WHERE subject = :subject AND metric = ANY(:metrics) AND known_at <= :as_of
             ORDER BY metric, period_type, period_start, period_end, unit_label, source_id,
                      known_at DESC
            """
        )
        rows = self.s.execute(
            sql, {"subject": subject, "metrics": sorted(set(metrics)), "as_of": as_of}
        )
        return [
            Fact(
                subject=r.subject,
                metric=r.metric,
                value=r.value,
                unit=Unit(
                    kind=UnitKind(r.unit_kind),
                    currency=r.currency,
                    scale=r.unit_scale,
                    label=r.unit_label,
                ),
                period=Period(
                    type=PeriodType(r.period_type), start=r.period_start, end=r.period_end
                ),
                provenance=Provenance(
                    source_id=r.source_id,
                    source_ref=r.source_ref,
                    nature=Nature(r.nature),
                    known_at=r.known_at,
                    known_at_is_estimated=r.known_at_is_estimated,
                    retrieved_at=r.retrieved_at,
                ),
            )
            for r in rows
        ]

    def bars_as_of(
        self, instrument: str, start: date, end: date, as_of: datetime
    ) -> dict[str, list[PriceBar]]:
        """Barre validate (concordi o da fonte singola, non l'archivio 'unchecked') note a
        ``as_of``, per fonte, in ordine di data. Per ogni giorno l'ultima versione nota: se
        l'ultima versione e' 'disputed' (smentita a posteriori da una seconda fonte) il
        giorno manca."""
        if as_of.tzinfo is None:
            raise ValueError("as_of deve avere un fuso orario")
        sql = text(
            """
            SELECT * FROM (
                SELECT DISTINCT ON (source_id, trade_date)
                       instrument, trade_date, open, high, low, close, volume, currency, nature,
                       source_id, source_ref, known_at, retrieved_at, adjustment, reconciliation
                  FROM price_bar
                 WHERE instrument = :instrument AND trade_date BETWEEN :start AND :end
                   AND known_at <= :as_of AND reconciliation <> 'unchecked'
                 ORDER BY source_id, trade_date, known_at DESC
            ) t
             WHERE reconciliation IN ('agreed', 'single_source')
             ORDER BY source_id, trade_date
            """
        )
        out: dict[str, list[PriceBar]] = {}
        params = {"instrument": instrument, "start": start, "end": end, "as_of": as_of}
        for r in self.s.execute(sql, params):
            out.setdefault(r.source_id, []).append(_bar(r))
        return out

    def bar_versions(
        self, instrument: str, source_id: str, start: date, end: date, as_of: datetime
    ) -> list[PriceBar]:
        """Tutte le versioni validate note a ``as_of`` di una fonte (anche quelle poi
        corrette): servono al backtest, che deve vedere a ogni data la versione di allora."""
        if as_of.tzinfo is None:
            raise ValueError("as_of deve avere un fuso orario")
        sql = text(
            """
            SELECT instrument, trade_date, open, high, low, close, volume, currency, nature,
                   source_id, source_ref, known_at, retrieved_at, adjustment
              FROM price_bar
             WHERE instrument = :instrument AND source_id = :source
               AND trade_date BETWEEN :start AND :end
               AND known_at <= :as_of AND reconciliation IN ('agreed', 'single_source')
             ORDER BY trade_date, known_at
            """
        )
        params = {
            "instrument": instrument,
            "source": source_id,
            "start": start,
            "end": end,
            "as_of": as_of,
        }
        return [_bar(r) for r in self.s.execute(sql, params)]

    def source_tier(self, source_id: str) -> SourceTier | None:
        tier = self.s.scalar(select(DataSource.tier).where(DataSource.id == source_id))
        return SourceTier(tier) if tier else None

    def bar_reconciliation(
        self, instrument: str, source_id: str, start: date, end: date, as_of: datetime
    ) -> dict[str, int]:
        """Giorni per esito del confronto tra fonti (ultima versione nota a ``as_of``)."""
        sql = text(
            """
            SELECT reconciliation, count(*) AS n FROM (
                SELECT DISTINCT ON (trade_date) reconciliation
                  FROM price_bar
                 WHERE instrument = :instrument AND source_id = :source
                   AND trade_date BETWEEN :start AND :end AND known_at <= :as_of
                   AND reconciliation <> 'unchecked'
                 ORDER BY trade_date, known_at DESC
            ) t GROUP BY reconciliation
            """
        )
        params = {
            "instrument": instrument,
            "source": source_id,
            "start": start,
            "end": end,
            "as_of": as_of,
        }
        return {r.reconciliation: int(r.n) for r in self.s.execute(sql, params)}

    def actions_as_of(self, instrument: str, as_of: datetime) -> list[CorporateAction]:
        """Dividendi e split noti a ``as_of``: per ogni fonte una riga per evento, la prima
        versione nota. Lo stesso evento riportato da due fonti compare due volte: le serie
        dei rendimenti usano solo gli eventi della fonte dei prezzi, chi usa gli split di
        tutte le fonti li deduplica (``unique_splits``). Prima una riga sola per evento
        poteva togliere a una fonte il suo split (Nvidia, 10 giugno 2024)."""
        sql = text(
            """
            SELECT DISTINCT ON (ex_date, kind, value, source_id)
                   instrument, ex_date, kind, value, currency, source_id, known_at, retrieved_at
              FROM corporate_action
             WHERE instrument = :instrument AND known_at <= :as_of
             ORDER BY ex_date, kind, value, source_id, known_at
            """
        )
        return [
            CorporateAction(
                instrument=r.instrument,
                ex_date=r.ex_date,
                kind=CorporateActionKind(r.kind),
                value=r.value,
                currency=r.currency,
                provenance=Provenance(
                    source_id=r.source_id,
                    nature=Nature.OBSERVED,
                    known_at=r.known_at,
                    retrieved_at=r.retrieved_at,
                ),
            )
            for r in self.s.execute(sql, {"instrument": instrument, "as_of": as_of})
        ]

    def save_calc_run(
        self,
        model_name: str,
        model_version: str,
        params: dict[str, Any],
        inputs: dict[str, Any],
        output: dict[str, Any],
        started_at: datetime,
        finished_at: datetime,
    ) -> int:
        """Registra un calcolo con parametri, impronta degli input e risultato (ADR 0002)."""
        digest = hashlib.sha256(
            json.dumps(inputs, sort_keys=True, default=str).encode()
        ).hexdigest()
        row = CalcRun(
            model_name=model_name,
            model_version=model_version,
            params=params,
            input_hash=digest,
            started_at=started_at,
            finished_at=finished_at,
            status="ok",
            output=output,
        )
        self.s.add(row)
        self.s.flush()
        return row.id

    def calc_run(self, run_id: int) -> CalcRun | None:
        return self.s.get(CalcRun, run_id)

    def calibration_trial_keys(self, model_name: str) -> set[str]:
        """Combinazioni simulate in tutte le tarature salvate, come "versione:chiave"
        (contatore delle prove, ADR 0043)."""
        sql = text(
            """
            SELECT DISTINCT coalesce(output->'simulazione'->>'versione', '') || ':' ||
                   (x->>'key') AS k
              FROM calc_run,
                   jsonb_array_elements(
                       coalesce(output->'simulazione'->'risultati', '[]'::jsonb)) AS x
             WHERE model_name = :m
            """
        )
        return {r.k for r in self.s.execute(sql, {"m": model_name}) if r.k}

    def calc_runs(
        self, limit: int = 50, model_name: str | None = None, instrument: str | None = None
    ) -> list[CalcRun]:
        """Ultimi calcoli registrati, dal piu' recente; il titolo e' quello della valutazione
        (params.instrument) o il titolo analizzato nei multipli (params.target.instrument)."""
        q = select(CalcRun).order_by(CalcRun.id.desc()).limit(limit)
        if model_name:
            q = q.where(CalcRun.model_name == model_name)
        if instrument:
            q = q.where(
                (CalcRun.params["instrument"].astext == instrument)
                | (CalcRun.params["target"]["instrument"].astext == instrument)
            )
        return list(self.s.scalars(q))

    def save_ai_analysis(self, row: AiAnalysisRow) -> int:
        """Registra un'analisi dell'AI (sola aggiunta, ADR 0010)."""
        self.s.add(row)
        self.s.flush()
        return row.id

    def ai_analysis(self, analysis_id: int) -> AiAnalysisRow | None:
        return self.s.get(AiAnalysisRow, analysis_id)

    def ai_analyses(self, calc_run_id: int | None = None, limit: int = 50) -> list[AiAnalysisRow]:
        q = select(AiAnalysisRow).order_by(AiAnalysisRow.id.desc()).limit(limit)
        if calc_run_id is not None:
            q = q.where(AiAnalysisRow.calc_run_id == calc_run_id)
        return list(self.s.scalars(q))

    def ai_spend_since(self, start: datetime) -> Decimal:
        """Spesa per l'API di Claude registrata da ``start`` (per il limite mensile):
        analisi della Fase 2, testi della Fase 5 e classificazione delle notizie."""
        a = self.s.scalar(
            select(func.coalesce(func.sum(AiAnalysisRow.cost_usd), 0)).where(
                AiAnalysisRow.created_at >= start
            )
        )
        c = self.s.scalar(
            select(func.coalesce(func.sum(AiCommentRow.cost_usd), 0)).where(
                AiCommentRow.created_at >= start
            )
        )
        n = self.s.scalar(
            select(func.coalesce(func.sum(NewsLabelRow.cost_usd), 0)).where(
                NewsLabelRow.created_at >= start
            )
        )
        return Decimal(a or 0) + Decimal(c or 0) + Decimal(n or 0)

    def ai_usage_rows(self, start: datetime) -> list[dict[str, Any]]:
        """Tutte le chiamate all'API di Claude da ``start``, in una forma sola (ADR 0056):
        momento, funzione, modello, modo, token e costo."""
        out: list[dict[str, Any]] = []
        for a in self.s.scalars(select(AiAnalysisRow).where(AiAnalysisRow.created_at >= start)):
            out.append({
                "created_at": a.created_at, "feature": "analisi", "model": a.model,
                "mode": "subito", "input_tokens": a.input_tokens,
                "output_tokens": a.output_tokens, "cost_usd": a.cost_usd,
            })  # fmt: skip
        for c in self.s.scalars(select(AiCommentRow).where(AiCommentRow.created_at >= start)):
            out.append({
                "created_at": c.created_at, "feature": c.kind, "model": c.model, "mode": c.mode,
                "input_tokens": c.input_tokens, "output_tokens": c.output_tokens,
                "cache_read_tokens": c.cache_read_tokens,
                "cache_write_tokens": c.cache_write_tokens, "cost_usd": c.cost_usd,
            })  # fmt: skip
        for n in self.s.scalars(select(NewsLabelRow).where(NewsLabelRow.created_at >= start)):
            out.append({
                "created_at": n.created_at, "feature": "notizie", "model": n.model,
                "mode": n.mode, "input_tokens": n.input_tokens,
                "output_tokens": n.output_tokens, "cache_read_tokens": n.cache_read_tokens,
                "cache_write_tokens": n.cache_write_tokens, "cost_usd": n.cost_usd,
            })  # fmt: skip
        return sorted(out, key=lambda r: r["created_at"])

    def ai_comments_since(self, kinds: tuple[str, ...], start: datetime) -> list[AiCommentRow]:
        """Testi AI dei tipi dati da ``start``, dal piu' vecchio (controllo di qualita',
        ADR 0059)."""
        q = (
            select(AiCommentRow)
            .where(AiCommentRow.kind.in_(kinds), AiCommentRow.created_at >= start)
            .order_by(AiCommentRow.created_at, AiCommentRow.id)
        )
        return list(self.s.scalars(q))

    def news_label_outcomes(self, start: datetime) -> list[tuple[str, str, str]]:
        """(modello, versione delle istruzioni, stato) delle notizie classificate da
        ``start`` (ADR 0059)."""
        q = select(NewsLabelRow.model, NewsLabelRow.prompt_version, NewsLabelRow.status).where(
            NewsLabelRow.created_at >= start
        )
        return [(m, v, st) for m, v, st in self.s.execute(q)]

    def ai_spend_by_kind(self, start: datetime) -> dict[str, Decimal]:
        q = (
            select(AiCommentRow.kind, func.sum(AiCommentRow.cost_usd))
            .where(AiCommentRow.created_at >= start)
            .group_by(AiCommentRow.kind)
        )
        out = {k: Decimal(v or 0) for k, v in self.s.execute(q)}
        a = self.s.scalar(
            select(func.coalesce(func.sum(AiAnalysisRow.cost_usd), 0)).where(
                AiAnalysisRow.created_at >= start
            )
        )
        out["analisi"] = Decimal(a or 0)
        n = self.s.scalar(
            select(func.coalesce(func.sum(NewsLabelRow.cost_usd), 0)).where(
                NewsLabelRow.created_at >= start
            )
        )
        out["notizie"] = Decimal(n or 0)
        return out

    # --- testi dell'AI per le decisioni (ADR 0029) -------------------------------------

    def save_ai_comment(self, row: AiCommentRow) -> int:
        self.s.add(row)
        self.s.flush()
        return row.id

    def ai_comment(self, comment_id: int) -> AiCommentRow | None:
        return self.s.get(AiCommentRow, comment_id)

    def ai_comments(
        self,
        instrument: str | None = None,
        kind: str | None = None,
        limit: int = 50,
        statuses: tuple[str, ...] | None = None,
    ) -> list[AiCommentRow]:
        """Testi piu' recenti prima."""
        q = select(AiCommentRow).order_by(AiCommentRow.created_at.desc(), AiCommentRow.id.desc())
        if instrument is not None:
            q = q.where(AiCommentRow.instrument == instrument)
        if kind is not None:
            q = q.where(AiCommentRow.kind == kind)
        if statuses is not None:
            q = q.where(AiCommentRow.status.in_(statuses))
        return list(self.s.scalars(q.limit(limit)))

    def save_ai_batch(self, row: AiBatchRow) -> int:
        self.s.add(row)
        self.s.flush()
        return row.id

    def ai_batches_since(self, kind: str, since: datetime) -> list[AiBatchRow]:
        q = select(AiBatchRow).where(AiBatchRow.kind == kind, AiBatchRow.created_at >= since)
        return list(self.s.scalars(q))

    def ai_batches_without_results(self, kind: str = "commento") -> list[AiBatchRow]:
        """Invii in blocco di un tipo di cui non e' ancora registrato nessun esito."""
        done = select(AiCommentRow.batch_id).where(AiCommentRow.batch_id.is_not(None))
        q = (
            select(AiBatchRow)
            .where(AiBatchRow.id.not_in(done), AiBatchRow.kind == kind)
            .order_by(AiBatchRow.id)
        )
        return list(self.s.scalars(q))

    def ai_batch(self, batch_id: int) -> AiBatchRow | None:
        return self.s.get(AiBatchRow, batch_id)

    def ai_comment_for_batch(self, batch_id: int) -> AiCommentRow | None:
        q = select(AiCommentRow).where(AiCommentRow.batch_id == batch_id).limit(1)
        return self.s.scalar(q)

    # --- report settimanale (ADR 0037) ------------------------------------------------

    def save_weekly_report(self, row: WeeklyReportRow) -> int:
        self.s.add(row)
        self.s.flush()
        return row.id

    def weekly_reports(self, limit: int = 12) -> list[WeeklyReportRow]:
        """Report piu' recenti prima (per settimana, poi per id)."""
        q = (
            select(WeeklyReportRow)
            .order_by(WeeklyReportRow.week_end.desc(), WeeklyReportRow.id.desc())
            .limit(limit)
        )
        return list(self.s.scalars(q))

    def weekly_report_for(self, week_end: date) -> WeeklyReportRow | None:
        q = (
            select(WeeklyReportRow)
            .where(WeeklyReportRow.week_end == week_end)
            .order_by(WeeklyReportRow.id.desc())
            .limit(1)
        )
        return self.s.scalar(q)

    def save_report_sent(self, row: WeeklyReportSentRow) -> int:
        self.s.add(row)
        self.s.flush()
        return row.id

    def report_sends(self, report_id: int) -> list[WeeklyReportSentRow]:
        q = (
            select(WeeklyReportSentRow)
            .where(WeeklyReportSentRow.report_id == report_id)
            .order_by(WeeklyReportSentRow.id)
        )
        return list(self.s.scalars(q))

    def save_ai_trial(self, row: AiTrialRow) -> int:
        self.s.add(row)
        self.s.flush()
        return row.id

    def ai_trial(self, trial_id: int | None = None) -> AiTrialRow | None:
        if trial_id is not None:
            return self.s.get(AiTrialRow, trial_id)
        return self.s.scalars(select(AiTrialRow).order_by(AiTrialRow.id.desc()).limit(1)).first()

    def trial_comments(self, trial_id: int) -> list[AiCommentRow]:
        q = select(AiCommentRow).where(AiCommentRow.trial_id == trial_id).order_by(AiCommentRow.id)
        return list(self.s.scalars(q))

    def save_ai_rating(self, row: AiRatingRow) -> int:
        self.s.add(row)
        self.s.flush()
        return row.id

    def latest_ratings(self, comment_ids: list[int]) -> dict[int, AiRatingRow]:
        """Ultimo voto di ogni testo (un voto si cambia aggiungendone uno nuovo)."""
        if not comment_ids:
            return {}
        q = (
            select(AiRatingRow)
            .where(AiRatingRow.comment_id.in_(comment_ids))
            .order_by(AiRatingRow.created_at, AiRatingRow.id)
        )
        return {r.comment_id: r for r in self.s.scalars(q)}

    def decision_snapshot(self, snapshot_id: int) -> DecisionSnapshotRow | None:
        return self.s.get(DecisionSnapshotRow, snapshot_id)

    # --- schede decisionali (ADR 0025) ---------------------------------------------------

    def save_decision(self, row: DecisionSnapshotRow) -> int:
        """Registra una scheda decisionale (sola aggiunta)."""
        self.s.add(row)
        self.s.flush()
        return row.id

    def last_decision(
        self, instrument: str, before: datetime | None = None
    ) -> DecisionSnapshotRow | None:
        """Ultima scheda del titolo, con dati noti entro ``before`` se indicato."""
        q = select(DecisionSnapshotRow).where(DecisionSnapshotRow.instrument == instrument)
        if before is not None:
            q = q.where(DecisionSnapshotRow.as_of <= before)
        q = q.order_by(DecisionSnapshotRow.as_of.desc(), DecisionSnapshotRow.id.desc()).limit(1)
        return self.s.scalars(q).first()

    def latest_decisions(self, as_of: datetime | None = None) -> list[DecisionSnapshotRow]:
        """Ultima scheda di ogni titolo (alla data, se indicata), in ordine di titolo."""
        rank = (
            func.row_number()
            .over(
                partition_by=DecisionSnapshotRow.instrument,
                order_by=(DecisionSnapshotRow.as_of.desc(), DecisionSnapshotRow.id.desc()),
            )
            .label("rk")
        )
        inner = select(DecisionSnapshotRow.id, rank)
        if as_of is not None:
            inner = inner.where(DecisionSnapshotRow.as_of <= as_of)
        sub = inner.subquery()
        q = (
            select(DecisionSnapshotRow)
            .join(sub, sub.c.id == DecisionSnapshotRow.id)
            .where(sub.c.rk == 1)
            .order_by(DecisionSnapshotRow.instrument)
        )
        return list(self.s.scalars(q))

    def decision_history(self, instrument: str, limit: int = 500) -> list[DecisionSnapshotRow]:
        """Schede del titolo dalla piu' vecchia alla piu' recente (al massimo ``limit``)."""
        q = (
            select(DecisionSnapshotRow)
            .where(DecisionSnapshotRow.instrument == instrument)
            .order_by(DecisionSnapshotRow.as_of.desc(), DecisionSnapshotRow.id.desc())
            .limit(limit)
        )
        return list(reversed(list(self.s.scalars(q))))

    # --- watchlist operativa (ADR 0026) ---

    def save_entry_target(self, row: EntryTargetRow) -> int:
        """Nuovo prezzo di ingresso tuo (sola aggiunta; prezzo None = tolto)."""
        self.s.add(row)
        self.s.flush()
        return row.id

    def entry_targets(self) -> dict[str, EntryTargetRow]:
        """Ultimo prezzo di ingresso tuo di ogni titolo (esclusi quelli tolti)."""
        rank = (
            func.row_number()
            .over(
                partition_by=EntryTargetRow.instrument,
                order_by=(EntryTargetRow.created_at.desc(), EntryTargetRow.id.desc()),
            )
            .label("rk")
        )
        sub = select(EntryTargetRow.id, rank).subquery()
        q = select(EntryTargetRow).join(sub, sub.c.id == EntryTargetRow.id).where(sub.c.rk == 1)
        return {r.instrument: r for r in self.s.scalars(q) if r.price is not None}

    def save_buy_check(self, row: BuyCheckRow) -> int:
        self.s.add(row)
        self.s.flush()
        return row.id

    def buy_checks(self, instrument: str, limit: int = 50) -> list[BuyCheckRow]:
        """Checklist salvate del titolo, dalla piu' recente."""
        q = (
            select(BuyCheckRow)
            .where(BuyCheckRow.instrument == instrument)
            .order_by(BuyCheckRow.created_at.desc(), BuyCheckRow.id.desc())
            .limit(limit)
        )
        return list(self.s.scalars(q))

    # --- avvisi notturni (ADR 0027) ---

    def save_alerts(self, rows: list[AlertLogRow]) -> None:
        self.s.add_all(rows)
        self.s.flush()

    def alert_refs(self, refs: list[str]) -> set[str]:
        """Quali di questi eventi hanno gia' un avviso registrato."""
        if not refs:
            return set()
        q = select(AlertLogRow.ref).where(AlertLogRow.ref.in_(refs))
        return set(self.s.scalars(q))

    def alert_keys_since(self, since: datetime) -> dict[str, datetime]:
        """Ultimo avviso registrato per ogni ``key`` da ``since``."""
        q = (
            select(AlertLogRow.key, func.max(AlertLogRow.created_at))
            .where(AlertLogRow.created_at >= since)
            .group_by(AlertLogRow.key)
        )
        return {k: t for k, t in self.s.execute(q).all()}

    def recent_alerts(self, since: datetime, limit: int = 200) -> list[AlertLogRow]:
        q = (
            select(AlertLogRow)
            .where(AlertLogRow.created_at >= since)
            .order_by(AlertLogRow.created_at.desc(), AlertLogRow.id)
            .limit(limit)
        )
        return list(self.s.scalars(q))

    # --- diario e portafoglio simulato (ADR 0028) ---

    def save_paper_order(self, row: PaperOrderRow) -> int:
        self.s.add(row)
        self.s.flush()
        return row.id

    def paper_orders(self) -> list[PaperOrderRow]:
        q = select(PaperOrderRow).order_by(PaperOrderRow.created_at, PaperOrderRow.id)
        return list(self.s.scalars(q))

    def save_journal(self, row: JournalEntryRow) -> int:
        self.s.add(row)
        self.s.flush()
        return row.id

    def journal(self) -> list[JournalEntryRow]:
        q = select(JournalEntryRow).order_by(JournalEntryRow.created_at, JournalEntryRow.id)
        return list(self.s.scalars(q))


def _bar(r: Any) -> PriceBar:
    return PriceBar(
        instrument=r.instrument,
        trade_date=r.trade_date,
        open=r.open,
        high=r.high,
        low=r.low,
        close=r.close,
        volume=r.volume,
        currency=r.currency,
        adjustment=PriceAdjustment(r.adjustment),
        provenance=Provenance(
            source_id=r.source_id,
            source_ref=r.source_ref,
            nature=Nature(r.nature),
            known_at=r.known_at,
            retrieved_at=r.retrieved_at,
        ),
    )


def _news(r: NewsItemRow) -> NewsItem:
    return NewsItem(
        instrument=r.instrument,
        kind=NewsKind(r.kind),
        published_at=r.published_at,
        headline=r.headline,
        summary=r.summary,
        url=r.url,
        publisher=r.publisher,
        categories=list(r.categories or []),
        provenance=Provenance(
            source_id=r.source_id,
            source_ref=r.source_ref,
            nature=Nature(r.nature),
            known_at=r.known_at,
            known_at_is_estimated=r.known_at_is_estimated,
            retrieved_at=r.retrieved_at,
        ),
    )
