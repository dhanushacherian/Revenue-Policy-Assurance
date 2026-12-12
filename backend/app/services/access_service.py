from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AuditEvent, Grant
from app.security.identity import Actor


def active_grants_for_actor(
    db: Session,
    actor: Actor,
    organization_id: UUID | None = None,
    scope_id: UUID | None = None,
) -> list[Grant]:
    statement = select(Grant).where(
        Grant.issuer == actor.issuer,
        Grant.subject == actor.subject,
        Grant.revoked_at.is_(None),
    )

    if organization_id is not None:
        statement = statement.where(Grant.organization_id == organization_id)
    if scope_id is not None:
        statement = statement.where(Grant.scope_id == scope_id)

    return list(db.scalars(statement).all())


def require_scope_role(
    db: Session,
    actor: Actor,
    organization_id: UUID,
    scope_id: UUID,
    allowed_roles: tuple[str, ...],
) -> Grant:
    """Check the actor's current database grant on every protected request."""

    grant = db.scalar(
        select(Grant).where(
            Grant.organization_id == organization_id,
            Grant.scope_id == scope_id,
            Grant.issuer == actor.issuer,
            Grant.subject == actor.subject,
            Grant.revoked_at.is_(None),
            Grant.role.in_(allowed_roles),
        )
    )

    if grant is None:
        # Do not disclose whether the organization or scope exists.
        raise HTTPException(status_code=404, detail="Resource not found")

    return grant


def write_access_audit(
    db: Session,
    actor: Actor,
    organization_id: UUID,
    scope_id: UUID,
    action: str,
    reference: str,
    result: str,
    correlation_id: str,
) -> None:
    db.add(
        AuditEvent(
            action=action,
            actor_issuer=actor.issuer,
            actor_subject=actor.subject,
            organization_id=organization_id,
            scope_id=scope_id,
            reference=reference,
            occurred_at=datetime.now(timezone.utc),
            result=result,
            correlation_id=correlation_id,
        )
    )
