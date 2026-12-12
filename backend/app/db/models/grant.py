from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


GRANT_ROLES = (
    "Organization Administrator",
    "Policy Analyst",
    "Policy Approver",
    "Release Manager",
    "Governance Auditor",
    "Operations Owner",
)


class Grant(Base):
    __tablename__ = "grants"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "scope_id"],
            ["scopes.organization_id", "scopes.id"],
            ondelete="RESTRICT",
            name="fk_grants_org_scope",
        ),
        CheckConstraint(
            "role IN ("
            "'Organization Administrator', "
            "'Policy Analyst', "
            "'Policy Approver', "
            "'Release Manager', "
            "'Governance Auditor', "
            "'Operations Owner'"
            ")",
            name="valid_role",
        ),
        Index(
            "uq_grants_active_subject_role_scope",
            "organization_id",
            "scope_id",
            "issuer",
            "subject",
            "role",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    scope_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    issuer: Mapped[str] = mapped_column(String(500), nullable=False)
    subject: Mapped[str] = mapped_column(String(500), nullable=False)
    role: Mapped[str] = mapped_column(String(64), nullable=False)
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
