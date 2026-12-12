from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db.models import AuditEvent, Grant, Organization, Scope
from app.security.identity import Actor


def provision_initial_scope(
    db: Session,
    operator: Actor,
    organization_name: str,
    scope_name: str,
    administrator_issuer: str,
    administrator_subject: str,
) -> dict:
    """Atomically provision an organization, scope and initial admin grant."""

    organization_name = organization_name.strip()
    scope_name = scope_name.strip()
    administrator_issuer = administrator_issuer.strip()
    administrator_subject = administrator_subject.strip()

    if not all((
        organization_name,
        scope_name,
        administrator_issuer,
        administrator_subject,
        operator.issuer,
        operator.subject,
    )):
        raise ValueError("All names and identity fields are required.")

    try:
        # Serialize attempts for the same organization across PostgreSQL
        # application processes. The lock is held until transaction completion.
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            lock_key = "p01-initial-organization:" + organization_name.casefold()
            db.execute(
                text(
                    "SELECT pg_advisory_xact_lock("
                    "hashtextextended(:lock_key, 0))"
                ),
                {"lock_key": lock_key},
            )

        existing_org = db.scalar(
            select(Organization).where(
                func.lower(Organization.name) == organization_name.casefold()
            )
        )
        if existing_org is not None:
            raise ValueError(
                "Organization already exists. No records were created."
            )

        organization = Organization(name=organization_name)
        db.add(organization)
        db.flush()

        scope = Scope(
            organization_id=organization.id,
            name=scope_name,
        )
        db.add(scope)
        db.flush()

        grant = Grant(
            organization_id=organization.id,
            scope_id=scope.id,
            issuer=administrator_issuer,
            subject=administrator_subject,
            role="Organization Administrator",
            granted_at=datetime.now(timezone.utc),
        )
        db.add(grant)
        db.flush()

        correlation_id = str(uuid4())
        db.add(
            AuditEvent(
                action="organization.scope.initially_provisioned",
                actor_issuer=operator.issuer,
                actor_subject=operator.subject,
                organization_id=organization.id,
                scope_id=scope.id,
                reference=(
                    f"organization={organization.id};"
                    f"scope={scope.id};grant={grant.id}"
                ),
                occurred_at=datetime.now(timezone.utc),
                result="success",
                correlation_id=correlation_id,
            )
        )

        db.commit()

        return {
            "organization_id": str(organization.id),
            "scope_id": str(scope.id),
            "initial_grant_id": str(grant.id),
            "correlation_id": correlation_id,
        }

    except Exception:
        db.rollback()
        raise
