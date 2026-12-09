"""Diario delle decisioni e portafoglio simulato in avanti (ADR 0028).

Solo aggiunta: una decisione non si modifica, si corregge con una riga datata
(``correzione``) o si commenta con una ``revisione``; un ordine non si cancella, si
annulla con un ordine ``annulla`` finche' non e' eseguito.

Revision ID: 0009
Revises: 0008
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE paper_order (
            id          bigserial PRIMARY KEY,
            created_at  timestamptz NOT NULL,
            decided     date NOT NULL,
            instrument  text NOT NULL,
            side        varchar(8) NOT NULL CHECK (side IN ('compra', 'vendi', 'annulla')),
            amount_eur  numeric CHECK (amount_eur IS NULL OR amount_eur > 0),
            sell_all    boolean NOT NULL DEFAULT false,
            target_id   bigint REFERENCES paper_order(id),
            note        text NOT NULL DEFAULT ''
        );
        CREATE INDEX paper_order_created ON paper_order (created_at, id);
        CREATE TRIGGER paper_order_append_only BEFORE UPDATE OR DELETE
            ON paper_order FOR EACH ROW EXECUTE FUNCTION forbid_change();

        CREATE TABLE journal_entry (
            id               bigserial PRIMARY KEY,
            created_at       timestamptz NOT NULL,
            decided          date NOT NULL,
            instrument       text NOT NULL,
            kind             varchar(12) NOT NULL
                             CHECK (kind IN ('decisione', 'revisione', 'correzione')),
            action           varchar(12)
                             CHECK (action IS NULL OR
                                    action IN ('compro', 'non_compro', 'vendo', 'aspetto')),
            parent_id        bigint REFERENCES journal_entry(id),
            horizon_months   integer,
            price            numeric,
            currency         varchar(3),
            snapshot_id      bigint REFERENCES decision_snapshot(id),
            buy_check_id     bigint REFERENCES buy_check(id),
            paper_order_id   bigint REFERENCES paper_order(id),
            thesis           text NOT NULL DEFAULT '',
            exit_condition   text NOT NULL DEFAULT '',
            note             text NOT NULL DEFAULT ''
        );
        CREATE INDEX journal_entry_created ON journal_entry (created_at DESC, id DESC);
        CREATE INDEX journal_entry_parent ON journal_entry (parent_id);
        CREATE TRIGGER journal_entry_append_only BEFORE UPDATE OR DELETE
            ON journal_entry FOR EACH ROW EXECUTE FUNCTION forbid_change();
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE journal_entry; DROP TABLE paper_order;")
