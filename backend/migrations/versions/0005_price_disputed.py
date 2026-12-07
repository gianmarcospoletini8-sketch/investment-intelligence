"""Prezzi smentiti a posteriori da una seconda fonte (ADR 0018): nuovo esito 'disputed'.

Una barra gia' salvata come 'single_source' che una seconda fonte arrivata dopo contraddice
riceve una nuova versione 'disputed' (solo aggiunta: la versione vecchia resta).

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE price_bar DROP CONSTRAINT price_bar_reconciliation_check;
        ALTER TABLE price_bar ADD CONSTRAINT price_bar_reconciliation_check
            CHECK (reconciliation IN
                   ('agreed','single_source','unchecked','not_comparable','disputed'));
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM price_bar WHERE reconciliation = 'disputed';
        ALTER TABLE price_bar DROP CONSTRAINT price_bar_reconciliation_check;
        ALTER TABLE price_bar ADD CONSTRAINT price_bar_reconciliation_check
            CHECK (reconciliation IN ('agreed','single_source','unchecked','not_comparable'));
        """
    )
