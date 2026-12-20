"""Robot jobs, status and latest camera frame."""
from alembic import op
import sqlalchemy as sa

revision = "20261128_robot_api"
down_revision = "9aae6dd76cc2"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("robot_jobs",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("vehicle_id", sa.Uuid(), sa.ForeignKey("vehicles.id"), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("result", sa.JSON()))
    op.create_index("ix_robot_jobs_vehicle_id", "robot_jobs", ["vehicle_id"])
    op.create_table("robot_status",
        sa.Column("vehicle_id", sa.Uuid(), sa.ForeignKey("vehicles.id"), primary_key=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("updated", sa.DateTime(timezone=True)),
        sa.Column("viewer_until", sa.DateTime(timezone=True)),
        sa.Column("frame", sa.LargeBinary()),
        sa.Column("frame_at", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_table("robot_status")
    op.drop_index("ix_robot_jobs_vehicle_id", table_name="robot_jobs")
    op.drop_table("robot_jobs")
