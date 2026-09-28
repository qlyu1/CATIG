"""Publish completed tasks as protected read-only examples."""

import sqlalchemy as sa

from alembic import op

revision = "20260921_0004"
down_revision = "20260914_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("design_tasks", sa.Column("is_example", sa.Boolean(), nullable=False, server_default=sa.text("0")))
    op.create_index("ix_design_tasks_example_created", "design_tasks", ["is_example", "created_at_ms"])


def downgrade() -> None:
    op.drop_index("ix_design_tasks_example_created", table_name="design_tasks")
    with op.batch_alter_table("design_tasks") as batch:
        batch.drop_column("is_example")
