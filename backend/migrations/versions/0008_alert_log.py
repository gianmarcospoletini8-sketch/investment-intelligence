"""Avvisi notturni (ADR 0027): ogni avviso generato, inviato o no.

Solo aggiunta: serve a non ripetere lo stesso avviso (stesso evento mai, stessa cosa non
prima di 7 giorni) e a mostrare gli avvisi recenti nella pagina.

Revision ID: 0008
Revises: 0007
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE alert_log (
            id          bigserial PRIMARY KEY,
            created_at  timestamptz NOT NULL,
            kind        varchar(32) NOT NULL,
            instrument  text NOT NULL,
            key         text NOT NULL,
            ref         text NOT NULL,
            text        text NOT NULL,
            data        jsonb NOT NULL DEFAULT '{}'::jsonb,
            sent        boolean NOT NULL,
            send_note   text NOT NULL DEFAULT ''
        );
        CREATE INDEX alert_log_created ON alert_log (created_at DESC);
        CREATE INDEX alert_log_key ON alert_log (key, created_at DESC);
        CREATE INDEX alert_log_ref ON alert_log (ref);
        CREATE TRIGGER alert_log_append_only BEFORE UPDATE OR DELETE
            ON alert_log FOR EACH ROW EXECUTE FUNCTION forbid_change();
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE alert_log;")
