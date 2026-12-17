"""Compensi contro risultati dalle deleghe DEF 14A (ADR 0074). Solo aggiunta.

Revision ID: 0021
Revises: 0020
"""

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE pay_filing (
            id              bigserial PRIMARY KEY,
            subject         text NOT NULL,
            accession       text NOT NULL,
            facts           integer NOT NULL,
            note            text NOT NULL DEFAULT '',
            source_id       text NOT NULL REFERENCES data_source(id),
            known_at        timestamptz NOT NULL,
            retrieved_at    timestamptz NOT NULL,
            UNIQUE (subject, accession)
        );
        CREATE TRIGGER pay_filing_append_only BEFORE UPDATE OR DELETE
            ON pay_filing FOR EACH ROW EXECUTE FUNCTION forbid_change();

        CREATE TABLE pay_fact (
            id              bigserial PRIMARY KEY,
            subject         text NOT NULL,
            accession       text NOT NULL,
            concept         text NOT NULL,
            period_end      date NOT NULL,
            value           numeric NOT NULL,
            source_id       text NOT NULL REFERENCES data_source(id),
            source_ref      text NOT NULL,
            nature          varchar(16) NOT NULL,
            known_at        timestamptz NOT NULL,
            known_at_is_estimated boolean NOT NULL DEFAULT false,
            retrieved_at    timestamptz NOT NULL,
            UNIQUE (subject, accession, concept, period_end)
        );
        CREATE INDEX pay_fact_subject ON pay_fact (subject, known_at);
        CREATE TRIGGER pay_fact_append_only BEFORE UPDATE OR DELETE
            ON pay_fact FOR EACH ROW EXECUTE FUNCTION forbid_change();
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE pay_fact; DROP TABLE pay_filing;")
