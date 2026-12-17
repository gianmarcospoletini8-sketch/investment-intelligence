"""Periodo di riflessione sugli acquisti fuori piano (ADR 0060).

Il diario accetta due tipi nuovi: "attesa" (acquisto fuori piano messo in pausa) e
"annullata" (attesa lasciata perdere). La conferma e' una normale "decisione" con
parent_id = attesa. La colonna ``wait`` tiene i motivi e l'importo simulato richiesto.

Revision ID: 0016
Revises: 0015
"""

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

OLD = "('decisione', 'revisione', 'correzione')"
NEW = "('decisione', 'revisione', 'correzione', 'attesa', 'annullata')"


def upgrade() -> None:
    op.execute("ALTER TABLE journal_entry DROP CONSTRAINT IF EXISTS journal_entry_kind_check")
    op.execute(f"ALTER TABLE journal_entry ADD CONSTRAINT journal_entry_kind_check CHECK (kind IN {NEW})")  # noqa: E501
    op.execute("ALTER TABLE journal_entry ADD COLUMN wait jsonb")


def downgrade() -> None:
    op.execute("ALTER TABLE journal_entry DROP COLUMN wait")
    op.execute("ALTER TABLE journal_entry DROP CONSTRAINT IF EXISTS journal_entry_kind_check")
    op.execute(f"ALTER TABLE journal_entry ADD CONSTRAINT journal_entry_kind_check CHECK (kind IN {OLD})")  # noqa: E501
