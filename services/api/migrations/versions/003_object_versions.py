"""Edited versions keep their parent and change. Approvals name exact stitches."""

import sqlalchemy as sa
from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    op.add_column("versions", sa.Column("parent_id", sa.UUID(), nullable=True))
    op.add_column("versions", sa.Column("change", sa.JSON(), nullable=True))
    op.create_foreign_key(
        "versions_parent_id_fkey",
        "versions",
        "versions",
        ["parent_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_versions_parent_id", "versions", ["parent_id"])
    op.create_table(
        "approvals",
        *(
            sa.Column(
                name,
                sa.UUID(),
                sa.ForeignKey(t + ".id", ondelete="RESTRICT"),
                nullable=False,
            )
            for name, t in (
                ("version_id", "versions"),
                ("job_id", "jobs"),
                ("user_id", "profiles"),
            )
        ),
        sa.Column("native", sa.String(), nullable=False),
        sa.Column("approved", sa.Boolean(), nullable=False),
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
    )
    for name in ("version_id", "job_id", "user_id", "created"):
        op.create_index("ix_approvals_" + name, "approvals", [name])


def downgrade():
    op.drop_table("approvals")
    op.drop_index("ix_versions_parent_id", table_name="versions")
    op.drop_constraint("versions_parent_id_fkey", "versions", type_="foreignkey")
    op.drop_column("versions", "change")
    op.drop_column("versions", "parent_id")
