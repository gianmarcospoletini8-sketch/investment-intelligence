"""Schema iniziale: fonti, fatti con tracciabilita' obbligatoria, prezzi, quarantena.

I vincoli qui sotto sono la seconda linea di difesa contro i dati senza fonte
(la prima sono i modelli Pydantic). Le tabelle dei dati sono di sola aggiunta.

Revision ID: 0001
Revises:
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

NATURES = "('official','observed','estimate','assumption','forecast','derived')"
PERIODS = "('instant','day','week','month','quarter','half_year','year','other')"

UPGRADE = f"""
CREATE TABLE data_source (
    id        varchar(64) PRIMARY KEY,
    name      text NOT NULL,
    tier      varchar(16) NOT NULL CHECK (tier IN ('official','third_party','unofficial')),
    license   varchar(16) NOT NULL
              CHECK (license IN ('personal','internal','redistributable')),
    homepage  text NOT NULL,
    notes     text NOT NULL DEFAULT ''
);

CREATE TABLE calc_run (
    id            bigserial PRIMARY KEY,
    model_name    text NOT NULL,
    model_version text NOT NULL,
    params        jsonb NOT NULL,
    input_hash    varchar(64) NOT NULL,
    started_at    timestamptz NOT NULL,
    finished_at   timestamptz,
    status        varchar(16) NOT NULL CHECK (status IN ('running','ok','failed')),
    output        jsonb
);

CREATE TABLE fact (
    id                    bigserial PRIMARY KEY,
    subject               text NOT NULL,
    metric                text NOT NULL,
    value                 numeric NOT NULL,
    unit_kind             varchar(32) NOT NULL,
    unit_label            text NOT NULL,
    unit_scale            double precision NOT NULL DEFAULT 1 CHECK (unit_scale > 0),
    currency              char(3),
    period_type           varchar(16) NOT NULL CHECK (period_type IN {PERIODS}),
    period_start          date,
    period_end            date NOT NULL,
    nature                varchar(16) NOT NULL CHECK (nature IN {NATURES}),
    source_id             varchar(64) NOT NULL REFERENCES data_source(id),
    source_ref            text,
    known_at              timestamptz NOT NULL,
    known_at_is_estimated boolean NOT NULL,
    retrieved_at          timestamptz NOT NULL,
    quality               real CHECK (quality BETWEEN 0 AND 1),
    calc_run_id           bigint REFERENCES calc_run(id),
    CONSTRAINT fact_money_has_currency CHECK (
        unit_kind NOT IN ('money','money_per_share','fx_rate') OR currency IS NOT NULL),
    CONSTRAINT fact_known_before_retrieved CHECK (known_at <= retrieved_at),
    CONSTRAINT fact_derived_has_run CHECK (nature <> 'derived' OR calc_run_id IS NOT NULL),
    CONSTRAINT fact_period_order CHECK (period_start IS NULL OR period_start <= period_end),
    CONSTRAINT fact_instant_shape CHECK ((period_type = 'instant') = (period_start IS NULL)),
    CONSTRAINT fact_version_unique UNIQUE NULLS NOT DISTINCT
        (subject, metric, period_type, period_start, period_end, unit_label,
         source_id, source_ref, known_at)
);
CREATE INDEX fact_lookup ON fact (subject, metric, known_at);

CREATE TABLE price_bar (
    id             bigserial PRIMARY KEY,
    instrument     text NOT NULL,
    trade_date     date NOT NULL,
    open           numeric CHECK (open > 0),
    high           numeric CHECK (high > 0),
    low            numeric CHECK (low > 0),
    close          numeric NOT NULL CHECK (close > 0),
    volume         numeric CHECK (volume >= 0),
    currency       char(3) NOT NULL,
    nature         varchar(16) NOT NULL CHECK (nature IN {NATURES}),
    source_id      varchar(64) NOT NULL REFERENCES data_source(id),
    source_ref     text,
    known_at       timestamptz NOT NULL,
    retrieved_at   timestamptz NOT NULL,
    reconciliation varchar(16) NOT NULL
                   CHECK (reconciliation IN ('agreed','single_source','unchecked')),
    CONSTRAINT price_known_before_retrieved CHECK (known_at <= retrieved_at),
    CONSTRAINT price_high_low CHECK (high IS NULL OR low IS NULL OR high >= low),
    CONSTRAINT price_version_unique UNIQUE (instrument, trade_date, source_id, known_at)
);
CREATE INDEX price_lookup ON price_bar (instrument, trade_date);

CREATE TABLE corporate_action (
    id           bigserial PRIMARY KEY,
    instrument   text NOT NULL,
    ex_date      date NOT NULL,
    kind         varchar(16) NOT NULL CHECK (kind IN ('cash_dividend','split')),
    value        numeric NOT NULL CHECK (value > 0),
    currency     char(3),
    source_id    varchar(64) NOT NULL REFERENCES data_source(id),
    known_at     timestamptz NOT NULL,
    retrieved_at timestamptz NOT NULL,
    CONSTRAINT action_dividend_currency CHECK (kind <> 'cash_dividend' OR currency IS NOT NULL),
    CONSTRAINT action_unique UNIQUE (instrument, ex_date, kind, source_id, known_at)
);

CREATE TABLE quarantine (
    id          bigserial PRIMARY KEY,
    source_id   varchar(64) NOT NULL REFERENCES data_source(id),
    entity      text NOT NULL,
    reason      text NOT NULL,
    payload     jsonb NOT NULL,
    detected_at timestamptz NOT NULL,
    resolved_at timestamptz,
    resolution  text
);

-- Sola aggiunta: un dato non si corregge sovrascrivendolo, si aggiunge una nuova versione.
CREATE FUNCTION forbid_change() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'la tabella % e'' di sola aggiunta: inserire una nuova versione',
        TG_TABLE_NAME;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER fact_append_only BEFORE UPDATE OR DELETE ON fact
    FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER price_append_only BEFORE UPDATE OR DELETE ON price_bar
    FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER action_append_only BEFORE UPDATE OR DELETE ON corporate_action
    FOR EACH ROW EXECUTE FUNCTION forbid_change();
"""

DOWNGRADE = """
DROP TABLE quarantine, corporate_action, price_bar, fact, calc_run, data_source;
DROP FUNCTION forbid_change();
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
