"""Analisi dell'AI Research Analyst (ADR 0010): pacchetto di evidenze, risposta, esito del
validatore e costo. Solo aggiunta: un'analisi non viene mai modificata.

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE ai_analysis (
            id            bigserial PRIMARY KEY,
            calc_run_id   bigint NOT NULL REFERENCES calc_run(id),
            created_at    timestamptz NOT NULL,
            model         text NOT NULL,
            prompt_version text NOT NULL,
            status        varchar(16) NOT NULL
                          CHECK (status IN ('validated','partial','rejected','refused','error')),
            evidence_pack jsonb NOT NULL,
            output        jsonb,
            validation    jsonb NOT NULL,
            input_tokens  integer NOT NULL DEFAULT 0 CHECK (input_tokens >= 0),
            output_tokens integer NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),
            cost_usd      numeric(12,6) NOT NULL DEFAULT 0 CHECK (cost_usd >= 0)
        );
        CREATE INDEX ai_analysis_run ON ai_analysis (calc_run_id, created_at DESC);
        CREATE INDEX ai_analysis_month ON ai_analysis (created_at);
        CREATE TRIGGER ai_analysis_append_only BEFORE UPDATE OR DELETE ON ai_analysis
            FOR EACH ROW EXECUTE FUNCTION forbid_change();
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE ai_analysis;")
