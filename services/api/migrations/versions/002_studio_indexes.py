"""Bound scans for workspace browsing and due job polling."""

from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.create_index(
        "ix_jobs_workspace_history", "jobs", ["workspace_id", "created", "id"]
    )
    op.create_index(
        "ix_projects_workspace_list", "projects", ["workspace_id", "created", "id"]
    )
    op.create_index("ix_jobs_dispatch", "jobs", ["state", "due"])


def downgrade():
    op.drop_index("ix_jobs_dispatch", table_name="jobs")
    op.drop_index("ix_projects_workspace_list", table_name="projects")
    op.drop_index("ix_jobs_workspace_history", table_name="jobs")
