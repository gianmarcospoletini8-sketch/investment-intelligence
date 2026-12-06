"""Tipo di rettifica dei prezzi ed eventi di quotazione per l'universo point-in-time.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

UPGRADE = """
-- Le barre gia' presenti vengono da Tiingo, che fornisce prezzi non rettificati.
ALTER TABLE price_bar ADD COLUMN adjustment varchar(16) NOT NULL DEFAULT 'raw'
    CHECK (adjustment IN ('raw','split','split_dividend','unknown'));
ALTER TABLE price_bar ALTER COLUMN adjustment DROP DEFAULT;
ALTER TABLE price_bar DROP CONSTRAINT price_bar_reconciliation_check;
ALTER TABLE price_bar ADD CONSTRAINT price_bar_reconciliation_check
    CHECK (reconciliation IN ('agreed','single_source','unchecked','not_comparable'));

CREATE TABLE listing_event (
    id                    bigserial PRIMARY KEY,
    instrument            text NOT NULL,
    venue                 text NOT NULL,
    event_type            varchar(16) NOT NULL
                          CHECK (event_type IN ('listed','seen','delisted','missing')),
    event_date            date NOT NULL,
    ticker                text,
    source_id             varchar(64) NOT NULL REFERENCES data_source(id),
    source_ref            text,
    nature                varchar(16) NOT NULL,
    known_at              timestamptz NOT NULL,
    known_at_is_estimated boolean NOT NULL,
    retrieved_at          timestamptz NOT NULL,
    CONSTRAINT listing_known_before_retrieved CHECK (known_at <= retrieved_at),
    CONSTRAINT listing_missing_is_estimated
        CHECK (event_type <> 'missing' OR known_at_is_estimated),
    CONSTRAINT listing_event_unique UNIQUE NULLS NOT DISTINCT
        (instrument, venue, event_type, event_date, source_id, source_ref)
);
CREATE INDEX listing_event_known ON listing_event (known_at);

CREATE TRIGGER listing_append_only BEFORE UPDATE OR DELETE ON listing_event
    FOR EACH ROW EXECUTE FUNCTION forbid_change();
"""

DOWNGRADE = """
DROP TABLE listing_event;
ALTER TABLE price_bar DROP CONSTRAINT price_bar_reconciliation_check;
ALTER TABLE price_bar ADD CONSTRAINT price_bar_reconciliation_check
    CHECK (reconciliation IN ('agreed','single_source','unchecked'));
ALTER TABLE price_bar DROP COLUMN adjustment;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
