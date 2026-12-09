"""Testi dell'AI per le decisioni (ADR 0029): commenti alle schede, avvocato del diavolo,
prova alla cieca dei modelli, invii in blocco e voti.

Solo aggiunta, come ai_analysis: ogni chiamata resta registrata con modello, token
(cache compresa) e costo stimato.

Revision ID: 0010
Revises: 0009
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE ai_batch (
            id           bigserial PRIMARY KEY,
            created_at   timestamptz NOT NULL,
            provider_id  text NOT NULL,
            kind         varchar(12) NOT NULL,
            model        text NOT NULL,
            items        jsonb NOT NULL
        );
        CREATE TRIGGER ai_batch_append_only BEFORE UPDATE OR DELETE
            ON ai_batch FOR EACH ROW EXECUTE FUNCTION forbid_change();

        CREATE TABLE ai_trial (
            id           bigserial PRIMARY KEY,
            created_at   timestamptz NOT NULL,
            instruments  jsonb NOT NULL,
            models       jsonb NOT NULL,
            seed         integer NOT NULL
        );
        CREATE TRIGGER ai_trial_append_only BEFORE UPDATE OR DELETE
            ON ai_trial FOR EACH ROW EXECUTE FUNCTION forbid_change();

        CREATE TABLE ai_comment (
            id                  bigserial PRIMARY KEY,
            created_at          timestamptz NOT NULL,
            kind                varchar(12) NOT NULL
                                CHECK (kind IN ('commento', 'avvocato', 'prova')),
            instrument          text NOT NULL,
            snapshot_id         bigint REFERENCES decision_snapshot(id),
            fingerprint         varchar(64) NOT NULL,
            model               text NOT NULL,
            effort              varchar(8) NOT NULL,
            prompt_version      text NOT NULL,
            mode                varchar(8) NOT NULL CHECK (mode IN ('subito', 'blocco')),
            status              varchar(16) NOT NULL,
            batch_id            bigint REFERENCES ai_batch(id),
            trial_id            bigint REFERENCES ai_trial(id),
            previous_id         bigint REFERENCES ai_comment(id),
            evidence_pack       jsonb NOT NULL,
            output              jsonb,
            validation          jsonb NOT NULL,
            input_tokens        integer NOT NULL DEFAULT 0,
            output_tokens       integer NOT NULL DEFAULT 0,
            cache_read_tokens   integer NOT NULL DEFAULT 0,
            cache_write_tokens  integer NOT NULL DEFAULT 0,
            cost_usd            numeric(12, 6) NOT NULL DEFAULT 0
        );
        CREATE INDEX ai_comment_instrument ON ai_comment (instrument, kind, created_at DESC);
        CREATE INDEX ai_comment_created ON ai_comment (created_at);
        CREATE INDEX ai_comment_batch ON ai_comment (batch_id);
        CREATE INDEX ai_comment_trial ON ai_comment (trial_id);
        CREATE TRIGGER ai_comment_append_only BEFORE UPDATE OR DELETE
            ON ai_comment FOR EACH ROW EXECUTE FUNCTION forbid_change();

        CREATE TABLE ai_rating (
            id          bigserial PRIMARY KEY,
            created_at  timestamptz NOT NULL,
            comment_id  bigint NOT NULL REFERENCES ai_comment(id),
            score       smallint NOT NULL CHECK (score BETWEEN 1 AND 5),
            note        text NOT NULL DEFAULT ''
        );
        CREATE INDEX ai_rating_comment ON ai_rating (comment_id, created_at DESC);
        CREATE TRIGGER ai_rating_append_only BEFORE UPDATE OR DELETE
            ON ai_rating FOR EACH ROW EXECUTE FUNCTION forbid_change();
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP TABLE ai_rating; DROP TABLE ai_comment; DROP TABLE ai_trial; DROP TABLE ai_batch;"
    )
