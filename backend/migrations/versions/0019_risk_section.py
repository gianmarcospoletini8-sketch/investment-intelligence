"""Fattori di rischio dei 10-K (ADR 0072).

``risk_section``: i paragrafi della sezione Item 1A di ogni 10-K letto (anche vuota, con la
nota, per non rileggerla). Nuovo tipo 'rischi' tra i testi AI. Solo aggiunta.

Revision ID: 0019
Revises: 0018
"""

from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE risk_section (
            id              bigserial PRIMARY KEY,
            subject         text NOT NULL,
            accession       text NOT NULL,
            report_date     date,
            paragraphs      jsonb NOT NULL,
            words           integer NOT NULL,
            note            text NOT NULL DEFAULT '',
            source_id       text NOT NULL REFERENCES data_source(id),
            source_ref      text NOT NULL,
            nature          varchar(16) NOT NULL,
            known_at        timestamptz NOT NULL,
            known_at_is_estimated boolean NOT NULL DEFAULT false,
            retrieved_at    timestamptz NOT NULL,
            UNIQUE (subject, accession)
        );
        CREATE INDEX risk_section_subject ON risk_section (subject, known_at);
        CREATE TRIGGER risk_section_append_only BEFORE UPDATE OR DELETE
            ON risk_section FOR EACH ROW EXECUTE FUNCTION forbid_change();

        ALTER TABLE ai_comment DROP CONSTRAINT ai_comment_kind_check;
        ALTER TABLE ai_comment ADD CONSTRAINT ai_comment_kind_check
            CHECK (kind IN ('commento', 'avvocato', 'prova', 'report', 'scenario', 'rischi'));
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM ai_comment WHERE kind = 'rischi';
        ALTER TABLE ai_comment DROP CONSTRAINT ai_comment_kind_check;
        ALTER TABLE ai_comment ADD CONSTRAINT ai_comment_kind_check
            CHECK (kind IN ('commento', 'avvocato', 'prova', 'report', 'scenario'));
        DROP TABLE risk_section;
        """
    )
