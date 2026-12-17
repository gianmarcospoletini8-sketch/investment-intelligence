"""Nuovi tipi di testo AI del gruppo N6 (ADR 0082-0085): perche' si e' mosso, cosa mi sono
perso, confronto ragionato, bilancio del trimestre. Solo il vincolo sui tipi.

Revision ID: 0022
Revises: 0021
"""

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

OLD = "'commento', 'avvocato', 'prova', 'report', 'scenario', 'rischi'"
NEW = OLD + ", 'movimento', 'assenza', 'confronto', 'bilancio'"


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
        DELETE FROM ai_comment WHERE kind IN ('movimento', 'assenza', 'confronto', 'bilancio');
        ALTER TABLE ai_comment DROP CONSTRAINT ai_comment_kind_check;
        ALTER TABLE ai_comment ADD CONSTRAINT ai_comment_kind_check CHECK (kind IN ({OLD}));
        """
    )
