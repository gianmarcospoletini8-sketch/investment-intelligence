"""Notizie e comunicati per titolo (ADR 0035).

Solo aggiunta, come gli altri dati di fonte: la stessa notizia (stessa fonte e stesso
identificativo) si salva una volta sola; se la fonte la riscrive, resta la prima versione.

Revision ID: 0011
Revises: 0010
"""

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE news_item (
            id                     bigserial PRIMARY KEY,
            instrument             text NOT NULL,
            kind                   varchar(12) NOT NULL CHECK (kind IN ('ufficiale', 'notizia')),
            published_at           timestamptz NOT NULL,
            headline               text NOT NULL CHECK (headline <> ''),
            summary                text NOT NULL DEFAULT '',
            url                    text NOT NULL DEFAULT '',
            publisher              text NOT NULL DEFAULT '',
            categories             jsonb NOT NULL DEFAULT '[]'::jsonb,
            source_id              varchar(64) NOT NULL REFERENCES data_source(id),
            source_ref             text NOT NULL,
            nature                 varchar(16) NOT NULL,
            known_at               timestamptz NOT NULL,
            known_at_is_estimated  boolean NOT NULL,
            retrieved_at           timestamptz NOT NULL,
            CONSTRAINT news_known_before_retrieved CHECK (known_at <= retrieved_at),
            CONSTRAINT news_item_unique UNIQUE (instrument, source_id, source_ref)
        );
        CREATE INDEX news_item_instrument ON news_item (instrument, published_at DESC);
        CREATE INDEX news_item_known ON news_item (known_at);
        CREATE TRIGGER news_item_append_only BEFORE UPDATE OR DELETE
            ON news_item FOR EACH ROW EXECUTE FUNCTION forbid_change();
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE news_item;")
