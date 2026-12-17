"""Scenario a parole (ADR 0063): nuovo tipo 'scenario' tra i testi AI.

Revision ID: 0017
Revises: 0016
"""

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE ai_comment DROP CONSTRAINT ai_comment_kind_check;
        ALTER TABLE ai_comment ADD CONSTRAINT ai_comment_kind_check
            CHECK (kind IN ('commento', 'avvocato', 'prova', 'report', 'scenario'));
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM ai_comment WHERE kind = 'scenario';
        ALTER TABLE ai_comment DROP CONSTRAINT ai_comment_kind_check;
        ALTER TABLE ai_comment ADD CONSTRAINT ai_comment_kind_check
            CHECK (kind IN ('commento', 'avvocato', 'prova', 'report'));
        """
    )
