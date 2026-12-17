"""Tabelle SQLAlchemy. Lo schema e' creato dalla migrazione Alembic 0001, che contiene anche
i vincoli e il trigger di sola aggiunta; queste definizioni servono per le query."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class DataSource(Base):
    __tablename__ = "data_source"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    tier: Mapped[str] = mapped_column(String(16))
    license: Mapped[str] = mapped_column(String(16))
    homepage: Mapped[str] = mapped_column(Text)
    notes: Mapped[str] = mapped_column(Text, default="")


class CalcRun(Base):
    __tablename__ = "calc_run"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    model_name: Mapped[str] = mapped_column(Text)
    model_version: Mapped[str] = mapped_column(Text)
    params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    input_hash: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16))
    output: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class FactRow(Base):
    __tablename__ = "fact"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    subject: Mapped[str] = mapped_column(Text)
    metric: Mapped[str] = mapped_column(Text)
    value: Mapped[Decimal] = mapped_column(Numeric)
    unit_kind: Mapped[str] = mapped_column(String(32))
    unit_label: Mapped[str] = mapped_column(Text)
    unit_scale: Mapped[float] = mapped_column(Float)
    currency: Mapped[str | None] = mapped_column(String(3))
    period_type: Mapped[str] = mapped_column(String(16))
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    nature: Mapped[str] = mapped_column(String(16))
    source_id: Mapped[str] = mapped_column(ForeignKey("data_source.id"))
    source_ref: Mapped[str | None] = mapped_column(Text)
    known_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    known_at_is_estimated: Mapped[bool] = mapped_column(Boolean)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    quality: Mapped[float | None] = mapped_column(Float)
    calc_run_id: Mapped[int | None] = mapped_column(ForeignKey("calc_run.id"))


class PriceBarRow(Base):
    __tablename__ = "price_bar"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    instrument: Mapped[str] = mapped_column(Text)
    trade_date: Mapped[date] = mapped_column(Date)
    open: Mapped[Decimal | None] = mapped_column(Numeric)
    high: Mapped[Decimal | None] = mapped_column(Numeric)
    low: Mapped[Decimal | None] = mapped_column(Numeric)
    close: Mapped[Decimal] = mapped_column(Numeric)
    volume: Mapped[Decimal | None] = mapped_column(Numeric)
    currency: Mapped[str] = mapped_column(String(3))
    nature: Mapped[str] = mapped_column(String(16))
    source_id: Mapped[str] = mapped_column(ForeignKey("data_source.id"))
    source_ref: Mapped[str | None] = mapped_column(Text)
    known_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reconciliation: Mapped[str] = mapped_column(String(16))
    adjustment: Mapped[str] = mapped_column(String(16))


class CorporateActionRow(Base):
    __tablename__ = "corporate_action"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    instrument: Mapped[str] = mapped_column(Text)
    ex_date: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(16))
    value: Mapped[Decimal] = mapped_column(Numeric)
    currency: Mapped[str | None] = mapped_column(String(3))
    source_id: Mapped[str] = mapped_column(ForeignKey("data_source.id"))
    known_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class QuarantineRow(Base):
    __tablename__ = "quarantine"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("data_source.id"))
    entity: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution: Mapped[str | None] = mapped_column(Text)


class ListingEventRow(Base):
    __tablename__ = "listing_event"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    instrument: Mapped[str] = mapped_column(Text)
    venue: Mapped[str] = mapped_column(Text)
    event_type: Mapped[str] = mapped_column(String(16))
    event_date: Mapped[date] = mapped_column(Date)
    ticker: Mapped[str | None] = mapped_column(Text)
    source_id: Mapped[str] = mapped_column(ForeignKey("data_source.id"))
    source_ref: Mapped[str | None] = mapped_column(Text)
    nature: Mapped[str] = mapped_column(String(16))
    known_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    known_at_is_estimated: Mapped[bool] = mapped_column(Boolean)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class JobRunRow(Base):
    __tablename__ = "job_run"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    job: Mapped[str] = mapped_column(Text)
    run_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB)


class AiAnalysisRow(Base):
    __tablename__ = "ai_analysis"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    calc_run_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("calc_run.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    model: Mapped[str] = mapped_column(Text)
    prompt_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16))
    evidence_pack: Mapped[dict[str, Any]] = mapped_column(JSONB)
    output: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    validation: Mapped[dict[str, Any]] = mapped_column(JSONB)
    input_tokens: Mapped[int] = mapped_column(Integer)
    output_tokens: Mapped[int] = mapped_column(Integer)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6))


class DecisionSnapshotRow(Base):
    __tablename__ = "decision_snapshot"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    instrument: Mapped[str] = mapped_column(Text)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    calc_run_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("calc_run.id"))
    model_version: Mapped[str] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(String(64))
    judgment: Mapped[str] = mapped_column(Text)
    zone: Mapped[str | None] = mapped_column(String(16))
    confidence: Mapped[float] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(3))
    price: Mapped[Decimal] = mapped_column(Numeric)
    base_value: Mapped[Decimal | None] = mapped_column(Numeric)
    entry_price: Mapped[Decimal | None] = mapped_column(Numeric)
    card: Mapped[dict[str, Any]] = mapped_column(JSONB)
    valuation: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class EntryTargetRow(Base):
    """Prezzo di ingresso scritto da te (ADR 0026); ``price`` None = tolto."""

    __tablename__ = "entry_target"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    instrument: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    price: Mapped[Decimal | None] = mapped_column(Numeric)
    currency: Mapped[str] = mapped_column(String(3))
    note: Mapped[str] = mapped_column(Text, default="")


class BuyCheckRow(Base):
    """Checklist prima di un acquisto, salvata com'era (ADR 0026)."""

    __tablename__ = "buy_check"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    instrument: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decision_snapshot_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("decision_snapshot.id")
    )
    model_version: Mapped[str] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(String(16))
    amount_eur: Mapped[Decimal] = mapped_column(Numeric)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)


class AlertLogRow(Base):
    """Avviso notturno generato, inviato o no (ADR 0027)."""

    __tablename__ = "alert_log"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    kind: Mapped[str] = mapped_column(String(32))
    instrument: Mapped[str] = mapped_column(Text)
    key: Mapped[str] = mapped_column(Text)
    ref: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    sent: Mapped[bool] = mapped_column(Boolean)
    send_note: Mapped[str] = mapped_column(Text, default="")


class PaperOrderRow(Base):
    """Ordine del portafoglio simulato (ADR 0028), eseguito alla seduta successiva."""

    __tablename__ = "paper_order"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided: Mapped[date] = mapped_column(Date)
    instrument: Mapped[str] = mapped_column(Text)
    side: Mapped[str] = mapped_column(String(8))
    amount_eur: Mapped[Decimal | None] = mapped_column(Numeric)
    sell_all: Mapped[bool] = mapped_column(Boolean, default=False)
    target_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("paper_order.id"))
    note: Mapped[str] = mapped_column(Text, default="")


class JournalEntryRow(Base):
    """Voce del diario: decisione, revisione, correzione (ADR 0028), attesa o attesa annullata
    (ADR 0060)."""

    __tablename__ = "journal_entry"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided: Mapped[date] = mapped_column(Date)
    instrument: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(12))
    action: Mapped[str | None] = mapped_column(String(12))
    parent_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("journal_entry.id"))
    horizon_months: Mapped[int | None] = mapped_column(Integer)
    price: Mapped[Decimal | None] = mapped_column(Numeric)
    currency: Mapped[str | None] = mapped_column(String(3))
    snapshot_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("decision_snapshot.id"))
    buy_check_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("buy_check.id"))
    paper_order_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("paper_order.id"))
    thesis: Mapped[str] = mapped_column(Text, default="")
    exit_condition: Mapped[str] = mapped_column(Text, default="")
    note: Mapped[str] = mapped_column(Text, default="")
    # condizioni misurabili della tesi (ADR 0053): [{"metric", "op", "threshold"}]
    conditions: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    # periodo di riflessione (ADR 0060), solo sulle righe "attesa": motivi e importo simulato
    wait: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class AiBatchRow(Base):
    """Invio in blocco a Claude (Batch API, ADR 0029): richieste per custom_id."""

    __tablename__ = "ai_batch"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    provider_id: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(12))
    model: Mapped[str] = mapped_column(Text)
    items: Mapped[dict[str, Any]] = mapped_column(JSONB)


class AiTrialRow(Base):
    """Prova alla cieca dei modelli (ADR 0029)."""

    __tablename__ = "ai_trial"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    instruments: Mapped[list[str]] = mapped_column(JSONB)
    models: Mapped[list[str]] = mapped_column(JSONB)
    seed: Mapped[int] = mapped_column(Integer)


class AiCommentRow(Base):
    """Testo dell'AI su una scheda: commento, avvocato del diavolo o prova (ADR 0029)."""

    __tablename__ = "ai_comment"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    kind: Mapped[str] = mapped_column(String(12))
    instrument: Mapped[str] = mapped_column(Text)
    snapshot_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("decision_snapshot.id"))
    fingerprint: Mapped[str] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(Text)
    effort: Mapped[str] = mapped_column(String(8))
    prompt_version: Mapped[str] = mapped_column(Text)
    mode: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(16))
    batch_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("ai_batch.id"))
    trial_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("ai_trial.id"))
    previous_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("ai_comment.id"))
    evidence_pack: Mapped[dict[str, Any]] = mapped_column(JSONB)
    output: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    validation: Mapped[dict[str, Any]] = mapped_column(JSONB)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_read_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_write_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), default=Decimal(0))


class AiRatingRow(Base):
    """Voto 1-5 dato da te a un testo della prova alla cieca (ADR 0029)."""

    __tablename__ = "ai_rating"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    comment_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("ai_comment.id"))
    score: Mapped[int] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(Text, default="")


class NewsItemRow(Base):
    """Notizia o comunicato su un titolo, com'era nella fonte (ADR 0035)."""

    __tablename__ = "news_item"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    instrument: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(12))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    headline: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(Text, default="")
    publisher: Mapped[str] = mapped_column(Text, default="")
    categories: Mapped[list[str]] = mapped_column(JSONB, default=list)
    source_id: Mapped[str] = mapped_column(ForeignKey("data_source.id"))
    source_ref: Mapped[str] = mapped_column(Text)
    nature: Mapped[str] = mapped_column(String(16))
    known_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    known_at_is_estimated: Mapped[bool] = mapped_column(Boolean)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EarningsDateRow(Base):
    """Data annunciata dei prossimi risultati, come nella fonte (ADR 0052)."""

    __tablename__ = "earnings_date"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    instrument: Mapped[str] = mapped_column(Text)
    report_date: Mapped[date] = mapped_column(Date)
    hour: Mapped[str] = mapped_column(String(3), default="")
    fiscal_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fiscal_quarter: Mapped[int | None] = mapped_column(Integer, nullable=True)
    eps_estimate: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("data_source.id"))
    source_ref: Mapped[str] = mapped_column(Text)
    nature: Mapped[str] = mapped_column(String(16))
    known_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    retrieved_on: Mapped[date] = mapped_column(Date)


class SegmentFilingRow(Base):
    """Bilancio annuale letto per i segmenti, anche se non ne aveva (ADR 0069)."""

    __tablename__ = "segment_filing"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    subject: Mapped[str] = mapped_column(Text)
    accession: Mapped[str] = mapped_column(Text)
    form: Mapped[str] = mapped_column(String(8))
    report_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    facts: Mapped[int] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(Text, default="")
    source_id: Mapped[str] = mapped_column(ForeignKey("data_source.id"))
    source_ref: Mapped[str] = mapped_column(Text)
    nature: Mapped[str] = mapped_column(String(16))
    known_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    known_at_is_estimated: Mapped[bool] = mapped_column(Boolean, default=False)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SegmentFactRow(Base):
    """Valore di un segmento in un esercizio, come nel deposito (ADR 0069)."""

    __tablename__ = "segment_fact"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    subject: Mapped[str] = mapped_column(Text)
    accession: Mapped[str] = mapped_column(Text)
    axis: Mapped[str] = mapped_column(Text)
    member: Mapped[str] = mapped_column(Text)
    concept: Mapped[str] = mapped_column(Text)
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    value: Mapped[Decimal] = mapped_column(Numeric)
    currency: Mapped[str] = mapped_column(String(8))
    source_id: Mapped[str] = mapped_column(ForeignKey("data_source.id"))
    source_ref: Mapped[str] = mapped_column(Text)
    nature: Mapped[str] = mapped_column(String(16))
    known_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    known_at_is_estimated: Mapped[bool] = mapped_column(Boolean, default=False)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RiskSectionRow(Base):
    """Paragrafi della sezione Item 1A di un 10-K (ADR 0072)."""

    __tablename__ = "risk_section"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    subject: Mapped[str] = mapped_column(Text)
    accession: Mapped[str] = mapped_column(Text)
    report_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    paragraphs: Mapped[list[str]] = mapped_column(JSONB)
    words: Mapped[int] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(Text, default="")
    source_id: Mapped[str] = mapped_column(ForeignKey("data_source.id"))
    source_ref: Mapped[str] = mapped_column(Text)
    nature: Mapped[str] = mapped_column(String(16))
    known_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    known_at_is_estimated: Mapped[bool] = mapped_column(Boolean, default=False)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CompanyProfileRow(Base):
    """Anagrafica SEC di una societa': nome e codice SIC (ADR 0073)."""

    __tablename__ = "company_profile"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    subject: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text, default="")
    sic: Mapped[str] = mapped_column(String(4), default="")
    sic_description: Mapped[str] = mapped_column(Text, default="")
    source_id: Mapped[str] = mapped_column(ForeignKey("data_source.id"))
    nature: Mapped[str] = mapped_column(String(16))
    known_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    retrieved_on: Mapped[date] = mapped_column(Date)


class PayFilingRow(Base):
    """Delega DEF 14A letta per i compensi, anche senza tabella (ADR 0074)."""

    __tablename__ = "pay_filing"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    subject: Mapped[str] = mapped_column(Text)
    accession: Mapped[str] = mapped_column(Text)
    facts: Mapped[int] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(Text, default="")
    source_id: Mapped[str] = mapped_column(ForeignKey("data_source.id"))
    known_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PayFactRow(Base):
    """Valore della tabella Pay versus Performance (ADR 0074)."""

    __tablename__ = "pay_fact"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    subject: Mapped[str] = mapped_column(Text)
    accession: Mapped[str] = mapped_column(Text)
    concept: Mapped[str] = mapped_column(Text)
    period_end: Mapped[date] = mapped_column(Date)
    value: Mapped[Decimal] = mapped_column(Numeric)
    source_id: Mapped[str] = mapped_column(ForeignKey("data_source.id"))
    source_ref: Mapped[str] = mapped_column(Text)
    nature: Mapped[str] = mapped_column(String(16))
    known_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    known_at_is_estimated: Mapped[bool] = mapped_column(Boolean, default=False)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class InsiderTradeRow(Base):
    """Operazione su azioni di un insider (modulo SEC 4 o 5, ADR 0125)."""

    __tablename__ = "insider_trade"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    issuer_cik: Mapped[str] = mapped_column(Text)
    ticker: Mapped[str] = mapped_column(Text)
    accession: Mapped[str] = mapped_column(Text)
    row_key: Mapped[str] = mapped_column(Text)
    form: Mapped[str] = mapped_column(Text)
    filing_date: Mapped[date] = mapped_column(Date)
    trans_date: Mapped[date] = mapped_column(Date)
    owner_cik: Mapped[str] = mapped_column(Text)
    owner_name: Mapped[str] = mapped_column(Text)
    relationship: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    code: Mapped[str] = mapped_column(String(2))
    acquired: Mapped[bool] = mapped_column(Boolean)
    shares: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    price: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    owned_after: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    direct: Mapped[bool] = mapped_column(Boolean)
    security: Mapped[str] = mapped_column(Text)
    source_id: Mapped[str] = mapped_column(ForeignKey("data_source.id"))
    known_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class InsiderQuarterRow(Base):
    """Trimestre del data set insider gia' letto (ADR 0125)."""

    __tablename__ = "insider_quarter"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    year: Mapped[int] = mapped_column(Integer)
    quarter: Mapped[int] = mapped_column(Integer)
    ciks: Mapped[int] = mapped_column(Integer)
    trades: Mapped[int] = mapped_column(Integer)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class NewsLabelRow(Base):
    """Classificazione AI di una notizia delle testate (ADR 0038)."""

    __tablename__ = "news_label"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    instrument: Mapped[str] = mapped_column(Text)
    source_id: Mapped[str] = mapped_column(ForeignKey("data_source.id"))
    source_ref: Mapped[str] = mapped_column(Text)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("ai_batch.id"), nullable=True)
    mode: Mapped[str] = mapped_column(String(8))
    model: Mapped[str] = mapped_column(Text)
    prompt_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12))
    about: Mapped[str | None] = mapped_column(String(10), nullable=True)
    topic: Mapped[str | None] = mapped_column(String(20), nullable=True)
    tone: Mapped[str | None] = mapped_column(String(10), nullable=True)
    relevance: Mapped[str | None] = mapped_column(String(6), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_read_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_write_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), default=Decimal(0))


class WeeklyReportRow(Base):
    """Fatti della settimana calcolati da Python, con l'eventuale invio a Claude (ADR 0037)."""

    __tablename__ = "weekly_report"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    week_end: Mapped[date] = mapped_column(Date)
    facts: Mapped[dict[str, Any]] = mapped_column(JSONB)
    fingerprint: Mapped[str] = mapped_column(String(64))
    batch_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("ai_batch.id"))
    ai_note: Mapped[str] = mapped_column(Text, default="")


class WeeklyReportSentRow(Base):
    """Invio del report su Telegram, riuscito o no (ADR 0037)."""

    __tablename__ = "weekly_report_sent"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    report_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("weekly_report.id"))
    with_ai: Mapped[bool] = mapped_column(Boolean)
    sent: Mapped[bool] = mapped_column(Boolean)
    note: Mapped[str] = mapped_column(Text, default="")
    text: Mapped[str] = mapped_column(Text)
