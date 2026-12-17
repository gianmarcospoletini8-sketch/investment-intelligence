"""Anagrafica SEC delle societa': codice di settore SIC (ADR 0073). Solo aggiunta.

Revision ID: 0020
Revises: 0019
"""

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE company_profile (
            id              bigserial PRIMARY KEY,
            subject         text NOT NULL,
            name            text NOT NULL DEFAULT '',
            sic             varchar(4) NOT NULL DEFAULT '',
            sic_description text NOT NULL DEFAULT '',
            source_id       text NOT NULL REFERENCES data_source(id),
            nature          varchar(16) NOT NULL,
            known_at        timestamptz NOT NULL,
            retrieved_at    timestamptz NOT NULL,
            retrieved_on    date NOT NULL,
            UNIQUE (subject, retrieved_on)
        );
        CREATE INDEX company_profile_subject ON company_profile (subject, retrieved_at DESC);
        CREATE TRIGGER company_profile_append_only BEFORE UPDATE OR DELETE
            ON company_profile FOR EACH ROW EXECUTE FUNCTION forbid_change();
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE company_profile;")
