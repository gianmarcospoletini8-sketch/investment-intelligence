"""Registro delle esecuzioni dei job (aggiornamenti notturni e recupero dei giorni persi).

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE job_run (
            id          bigserial PRIMARY KEY,
            job         text NOT NULL,
            run_date    date NOT NULL,
            status      varchar(16) NOT NULL CHECK (status IN ('ok','failed','unrecoverable')),
            started_at  timestamptz NOT NULL,
            finished_at timestamptz NOT NULL,
            details     jsonb NOT NULL,
            CONSTRAINT job_run_time_order CHECK (finished_at >= started_at)
        );
        CREATE INDEX job_run_lookup ON job_run (job, status, run_date);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE job_run;")
