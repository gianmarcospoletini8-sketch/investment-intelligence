"""Watchlist operativa (ADR 0026): prezzi di ingresso tuoi e checklist prima di un acquisto.

Solo aggiunta: un nuovo prezzo di ingresso si aggiunge (prezzo NULL = tolto) e vale
l'ultimo; ogni checklist salvata resta com'era.

Revision ID: 0007
Revises: 0006
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE entry_target (
            id          bigserial PRIMARY KEY,
            instrument  text NOT NULL,
            created_at  timestamptz NOT NULL,
            price       numeric CHECK (price IS NULL OR price > 0),
            currency    varchar(3) NOT NULL,
            note        text NOT NULL DEFAULT ''
        );
        CREATE INDEX entry_target_instrument ON entry_target (instrument, created_at DESC, id DESC);
        CREATE TRIGGER entry_target_append_only BEFORE UPDATE OR DELETE
            ON entry_target FOR EACH ROW EXECUTE FUNCTION forbid_change();

        CREATE TABLE buy_check (
            id                    bigserial PRIMARY KEY,
            instrument            text NOT NULL,
            created_at            timestamptz NOT NULL,
            as_of                 timestamptz NOT NULL,
            decision_snapshot_id  bigint REFERENCES decision_snapshot(id),
            model_version         text NOT NULL,
            outcome               varchar(16) NOT NULL,
            amount_eur            numeric NOT NULL CHECK (amount_eur >= 0),
            result                jsonb NOT NULL
        );
        CREATE INDEX buy_check_instrument ON buy_check (instrument, created_at DESC, id DESC);
        CREATE TRIGGER buy_check_append_only BEFORE UPDATE OR DELETE
            ON buy_check FOR EACH ROW EXECUTE FUNCTION forbid_change();
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE buy_check; DROP TABLE entry_target;")
