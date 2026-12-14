"""Report settimanale (Fase 5.6, ADR 0037).

- ``weekly_report``: i fatti della settimana calcolati da Python, uno per settimana
  (venerdi' di chiusura), con l'eventuale invio in blocco a Claude.
- ``weekly_report_sent``: l'invio su Telegram (o il tentativo), una riga per invio.
- ``ai_comment`` accetta il tipo 'report': il testo di Claude sul report e' registrato come
  gli altri testi dell'AI, con token e costo, e conta nel limite mensile.

Solo aggiunta, come le altre tabelle della Fase 5.

Revision ID: 0012
Revises: 0011
"""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE weekly_report (
            id           bigserial PRIMARY KEY,
            created_at   timestamptz NOT NULL,
            week_end     date NOT NULL,
            facts        jsonb NOT NULL,
            fingerprint  varchar(64) NOT NULL,
            batch_id     bigint REFERENCES ai_batch(id),
            ai_note      text NOT NULL DEFAULT ''
        );
        CREATE INDEX weekly_report_week ON weekly_report (week_end DESC, id DESC);
        CREATE TRIGGER weekly_report_append_only BEFORE UPDATE OR DELETE
            ON weekly_report FOR EACH ROW EXECUTE FUNCTION forbid_change();

        CREATE TABLE weekly_report_sent (
            id          bigserial PRIMARY KEY,
            created_at  timestamptz NOT NULL,
            report_id   bigint NOT NULL REFERENCES weekly_report(id),
            with_ai     boolean NOT NULL,
            sent        boolean NOT NULL,
            note        text NOT NULL DEFAULT '',
            text        text NOT NULL
        );
        CREATE INDEX weekly_report_sent_report ON weekly_report_sent (report_id);
        CREATE TRIGGER weekly_report_sent_append_only BEFORE UPDATE OR DELETE
            ON weekly_report_sent FOR EACH ROW EXECUTE FUNCTION forbid_change();

        ALTER TABLE ai_comment DROP CONSTRAINT ai_comment_kind_check;
        ALTER TABLE ai_comment ADD CONSTRAINT ai_comment_kind_check
            CHECK (kind IN ('commento', 'avvocato', 'prova', 'report'));
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM ai_comment WHERE kind = 'report';
        ALTER TABLE ai_comment DROP CONSTRAINT ai_comment_kind_check;
        ALTER TABLE ai_comment ADD CONSTRAINT ai_comment_kind_check
            CHECK (kind IN ('commento', 'avvocato', 'prova'));
        DROP TABLE weekly_report_sent;
        DROP TABLE weekly_report;
        """
    )
