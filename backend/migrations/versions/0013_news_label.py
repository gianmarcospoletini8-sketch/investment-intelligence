"""Classificazione AI delle notizie delle testate (ADR 0038).

Una riga per notizia classificata (la principale di ogni storia): argomento, tono,
rilevanza e se riguarda davvero la societa', con modello, versione delle istruzioni, token
e costo (la parte della richiesta che le spetta). Conta nel limite mensile di spesa.
Solo aggiunta: una nuova classificazione (per esempio con istruzioni nuove) e' una riga
nuova; vale la piu' recente.

Revision ID: 0013
Revises: 0012
"""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE news_label (
            id                  bigserial PRIMARY KEY,
            created_at          timestamptz NOT NULL,
            instrument          text NOT NULL,
            source_id           text NOT NULL REFERENCES data_source(id),
            source_ref          text NOT NULL,
            batch_id            bigint REFERENCES ai_batch(id),
            mode                varchar(8) NOT NULL CHECK (mode IN ('subito', 'blocco')),
            model               text NOT NULL,
            prompt_version      text NOT NULL,
            status              varchar(12) NOT NULL CHECK (status IN ('ok', 'error', 'refused')),
            about               varchar(10),
            topic               varchar(20),
            tone                varchar(10),
            relevance           varchar(6),
            error               text,
            input_tokens        integer NOT NULL DEFAULT 0,
            output_tokens       integer NOT NULL DEFAULT 0,
            cache_read_tokens   integer NOT NULL DEFAULT 0,
            cache_write_tokens  integer NOT NULL DEFAULT 0,
            cost_usd            numeric(12, 6) NOT NULL DEFAULT 0
        );
        CREATE INDEX news_label_item ON news_label (instrument, source_id, source_ref, id DESC);
        CREATE INDEX news_label_created ON news_label (created_at);
        CREATE INDEX news_label_batch ON news_label (batch_id);
        CREATE TRIGGER news_label_append_only BEFORE UPDATE OR DELETE
            ON news_label FOR EACH ROW EXECUTE FUNCTION forbid_change();
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE news_label;")
