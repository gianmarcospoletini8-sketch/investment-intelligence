"""Schede decisionali (ADR 0025): una riga per titolo ogni volta che i dati cambiano.

Solo aggiunta, come calc_run e ai_analysis: lo storico delle valutazioni non si riscrive.

Revision ID: 0006
Revises: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE decision_snapshot (
            id              bigserial PRIMARY KEY,
            instrument      text NOT NULL,
            as_of           timestamptz NOT NULL,
            created_at      timestamptz NOT NULL,
            calc_run_id     bigint NOT NULL REFERENCES calc_run(id),
            model_version   text NOT NULL,
            fingerprint     varchar(64) NOT NULL,
            judgment        text NOT NULL,
            zone            varchar(16),
            confidence      double precision NOT NULL
                            CHECK (confidence >= 0 AND confidence <= 1),
            currency        varchar(3) NOT NULL,
            price           numeric NOT NULL,
            base_value      numeric,
            entry_price     numeric,
            card            jsonb NOT NULL,
            valuation       jsonb
        );
        CREATE INDEX decision_snapshot_instrument
            ON decision_snapshot (instrument, as_of DESC, id DESC);
        CREATE TRIGGER decision_snapshot_append_only BEFORE UPDATE OR DELETE
            ON decision_snapshot FOR EACH ROW EXECUTE FUNCTION forbid_change();
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE decision_snapshot;")
