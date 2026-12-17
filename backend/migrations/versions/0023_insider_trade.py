"""Operazioni degli insider dai moduli SEC 3/4/5 (ADR 0125). Solo aggiunta.

Revision ID: 0023
Revises: 0022
"""

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE insider_trade (
            id              bigserial PRIMARY KEY,
            issuer_cik      text NOT NULL,
            ticker          text NOT NULL,
            accession       text NOT NULL,
            row_key         text NOT NULL,
            form            text NOT NULL,
            filing_date     date NOT NULL,
            trans_date      date NOT NULL,
            owner_cik       text NOT NULL,
            owner_name      text NOT NULL,
            relationship    text NOT NULL,
            title           text NOT NULL,
            code            varchar(2) NOT NULL,
            acquired        boolean NOT NULL,
            shares          numeric,
            price           numeric,
            owned_after     numeric,
            direct          boolean NOT NULL,
            security        text NOT NULL,
            source_id       text NOT NULL REFERENCES data_source(id),
            known_at        timestamptz NOT NULL,
            retrieved_at    timestamptz NOT NULL,
            UNIQUE (accession, row_key)
        );
        CREATE INDEX insider_trade_issuer ON insider_trade (issuer_cik, trans_date);
        CREATE TRIGGER insider_trade_append_only BEFORE UPDATE OR DELETE
            ON insider_trade FOR EACH ROW EXECUTE FUNCTION forbid_change();

        CREATE TABLE insider_quarter (
            id              bigserial PRIMARY KEY,
            year            integer NOT NULL,
            quarter         integer NOT NULL CHECK (quarter BETWEEN 1 AND 4),
            ciks            integer NOT NULL,
            trades          integer NOT NULL,
            retrieved_at    timestamptz NOT NULL
        );
        CREATE TRIGGER insider_quarter_append_only BEFORE UPDATE OR DELETE
            ON insider_quarter FOR EACH ROW EXECUTE FUNCTION forbid_change();
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE insider_quarter; DROP TABLE insider_trade;")
