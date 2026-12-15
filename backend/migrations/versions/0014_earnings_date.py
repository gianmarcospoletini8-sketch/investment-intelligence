"""Date annunciate dei prossimi risultati (ADR 0052).

Una riga per societa', data e giorno di scarico: se la societa' sposta la data, la riga
nuova arriva con lo scarico successivo e vale quella dello scarico piu' recente. Solo
aggiunta.

Revision ID: 0014
Revises: 0013
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE earnings_date (
            id              bigserial PRIMARY KEY,
            instrument      text NOT NULL,
            report_date     date NOT NULL,
            hour            varchar(3) NOT NULL DEFAULT '',
            fiscal_year     integer,
            fiscal_quarter  integer,
            eps_estimate    double precision,
            source_id       text NOT NULL REFERENCES data_source(id),
            source_ref      text NOT NULL,
            nature          varchar(16) NOT NULL,
            known_at        timestamptz NOT NULL,
            retrieved_at    timestamptz NOT NULL,
            retrieved_on    date NOT NULL,
            CHECK (known_at <= retrieved_at),
            UNIQUE (instrument, source_id, source_ref, retrieved_on)
        );
        CREATE INDEX earnings_date_instrument ON earnings_date (instrument, retrieved_at DESC);
        CREATE TRIGGER earnings_date_append_only BEFORE UPDATE OR DELETE
            ON earnings_date FOR EACH ROW EXECUTE FUNCTION forbid_change();
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE earnings_date;")
