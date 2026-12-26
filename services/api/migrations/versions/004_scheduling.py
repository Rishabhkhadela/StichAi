"""Jobs know whether they are large and handed over. Attempts keep their waiting time."""

import sqlalchemy as sa
from alembic import op

revision = "004"
down_revision = "003"


def upgrade():
    for name in ("large", "sent"):
        op.add_column(
            "jobs",
            # The default also lets the former program go on until it is replaced.
            sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.false()),
        )
    op.add_column("attempts", sa.Column("queued_ms", sa.Integer(), nullable=True))


def downgrade():
    op.drop_column("attempts", "queued_ms")
    op.drop_column("jobs", "sent")
    op.drop_column("jobs", "large")
