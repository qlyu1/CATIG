"""Keep status reads independent of the submitted gene list size."""

import sqlalchemy as sa

from alembic import op

revision = "20260914_0003"
down_revision = "20260914_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("design_tasks", sa.Column("summary", sa.JSON(), nullable=False, server_default="{}"))
    op.execute("""
        UPDATE design_tasks SET summary = json_object(
            'project_name', json_extract(specification, '$.project.name'),
            'species', json_extract(specification, '$.organism.species'),
            'assembly', json_extract(specification, '$.organism.assembly'),
            'mode', json_extract(specification, '$.experiment.mode'),
            'target_count', json_array_length(specification, '$.targets'),
            'skipped_target_count', COALESCE(json_array_length(specification, '$.skipped_targets'), 0)
        )
    """)


def downgrade() -> None:
    with op.batch_alter_table("design_tasks") as batch:
        batch.drop_column("summary")
