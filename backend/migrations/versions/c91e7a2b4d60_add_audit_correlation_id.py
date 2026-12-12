"""Add correlation IDs to audit events."""

from alembic import op
import sqlalchemy as sa

revision = "c91e7a2b4d60"
down_revision = "d6047f961f2d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "audit_events",
        sa.Column("correlation_id", sa.String(length=36), nullable=True),
    )
    op.create_index(
        "ix_audit_events_correlation_id",
        "audit_events",
        ["correlation_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_audit_events_correlation_id",
        table_name="audit_events",
    )
    op.drop_column("audit_events", "correlation_id")