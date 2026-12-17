"""Ricavi e utile per segmento dai bilanci XBRL della SEC (ADR 0069).

``segment_filing``: un bilancio annuale letto, anche senza segmenti (non si rilegge).
``segment_fact``: i valori per segmento come scritti nel deposito. Solo aggiunta.

Revision ID: 0018
Revises: 0017
"""

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE segment_filing (
            id              bigserial PRIMARY KEY,
            subject         text NOT NULL,
            accession       text NOT NULL,
            form            varchar(8) NOT NULL,
            report_date     date,
            facts           integer NOT NULL,
            note            text NOT NULL DEFAULT '',
            source_id       text NOT NULL REFERENCES data_source(id),
            source_ref      text NOT NULL,
            nature          varchar(16) NOT NULL,
            known_at        timestamptz NOT NULL,
            known_at_is_estimated boolean NOT NULL DEFAULT false,
            retrieved_at    timestamptz NOT NULL,
            UNIQUE (subject, accession)
        );
        CREATE TRIGGER segment_filing_append_only BEFORE UPDATE OR DELETE
            ON segment_filing FOR EACH ROW EXECUTE FUNCTION forbid_change();

        CREATE TABLE segment_fact (
            id              bigserial PRIMARY KEY,
            subject         text NOT NULL,
            accession       text NOT NULL,
            axis            text NOT NULL,
            member          text NOT NULL,
            concept         text NOT NULL,
            period_start    date NOT NULL,
            period_end      date NOT NULL,
            value           numeric NOT NULL,
            currency        varchar(8) NOT NULL,
            source_id       text NOT NULL REFERENCES data_source(id),
            source_ref      text NOT NULL,
            nature          varchar(16) NOT NULL,
            known_at        timestamptz NOT NULL,
            known_at_is_estimated boolean NOT NULL DEFAULT false,
            retrieved_at    timestamptz NOT NULL,
            CHECK (period_start < period_end),
            UNIQUE (subject, accession, axis, member, concept, period_start, period_end)
        );
        CREATE INDEX segment_fact_subject ON segment_fact (subject, known_at);
        CREATE TRIGGER segment_fact_append_only BEFORE UPDATE OR DELETE
            ON segment_fact FOR EACH ROW EXECUTE FUNCTION forbid_change();
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE segment_fact; DROP TABLE segment_filing;")
