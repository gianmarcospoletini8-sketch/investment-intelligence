"""Condizioni misurabili della tesi sulle voci del diario (ADR 0053).

Colonna facoltativa sulle decisioni e sulle correzioni: la correzione piu' recente con
condizioni vale per la decisione. Le righe restano solo aggiunta.

Revision ID: 0015
Revises: 0014
"""

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE journal_entry ADD COLUMN conditions jsonb")


def downgrade() -> None:
    op.execute("ALTER TABLE journal_entry DROP COLUMN conditions")
