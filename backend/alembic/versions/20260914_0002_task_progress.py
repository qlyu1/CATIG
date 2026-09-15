"""Persist bounded task-internal progress counters without changing task ownership."""

import sqlalchemy as sa

from alembic import op

revision = "20260914_0002"
down_revision = "20260904_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("design_tasks", sa.Column("progress_details", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("design_tasks") as batch:
        batch.drop_column("progress_details")
