"""Keep an execution journal without changing existing job payloads."""

from alembic import op
import sqlalchemy as sa

revision = "91fc2d78a410"
down_revision = "40b2b03d6c71"


def upgrade():
    op.create_table(
        "job_attempts",
        sa.Column(
            "job_id", sa.String(32), sa.ForeignKey("async_tasks.id"), primary_key=True
        ),
        sa.Column("number", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column(
            "trace_id", sa.String(32), sa.ForeignKey("agent_traces.id"), unique=True
        ),
        sa.Column("started", sa.BigInteger, nullable=False),
        sa.Column("deadline", sa.BigInteger, nullable=False),
        sa.Column("finished", sa.BigInteger),
        sa.Column("outcome", sa.String(24), nullable=False),
    )
    op.create_index("ix_attempt_expiry", "job_attempts", ["outcome", "deadline"])


def downgrade():
    op.drop_table("job_attempts")
