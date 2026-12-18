"""Nuovi tipi di testo AI: domanda in italiano tradotta in screen (ADR 0128) e riassunto
trimestrale (ADR 0129). Solo il vincolo sui tipi.

Revision ID: 0024
Revises: 0023
"""

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

OLD = (
    "'commento', 'avvocato', 'prova', 'report', 'scenario', 'rischi', "
    "'movimento', 'assenza', 'confronto', 'bilancio'"
)
NEW = OLD + ", 'domanda', 'trimestrale'"


def upgrade() -> None:
    op.execute(
        f"""
        ALTER TABLE ai_comment DROP CONSTRAINT ai_comment_kind_check;
        ALTER TABLE ai_comment ADD CONSTRAINT ai_comment_kind_check CHECK (kind IN ({NEW}));
        """
    )


def downgrade() -> None:
    op.execute(
        f"""
        DELETE FROM ai_comment WHERE kind IN ('domanda', 'trimestrale');
        ALTER TABLE ai_comment DROP CONSTRAINT ai_comment_kind_check;
        ALTER TABLE ai_comment ADD CONSTRAINT ai_comment_kind_check CHECK (kind IN ({OLD}));
        """
    )
