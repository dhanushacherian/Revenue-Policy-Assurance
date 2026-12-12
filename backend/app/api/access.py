from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import GRANT_ROLES, Grant, Organization, Scope
from app.db.session import get_db
from app.security.identity import Actor, get_current_actor
from app.services.access_service import (
    active_grants_for_actor,
    require_scope_role,
    write_access_audit,
)

router = APIRouter(prefix="/access", tags=["P01 Access"])

ADMIN_ROLE = ("Organization Administrator",)
READ_ROLES = ("Organization Administrator", "Governance Auditor")


class GrantCreate(BaseModel):
    issuer: str = Field(min_length=1, max_length=500)
    subject: str = Field(min_length=1, max_length=500)
    role: str


class GrantView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    organization_id: UUID
    scope_id: UUID
    issuer: str
    subject: str
    role: str
    granted_at: datetime
    revoked_at: datetime | None


class ScopeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    authorizing_scope_id: UUID


class ScopeView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    organization_id: UUID
    name: str
    created_at: datetime


@router.get("/me")
def get_my_access(
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
):
    grants = active_grants_for_actor(db, actor)
    return {
        "issuer": actor.issuer,
        "subject": actor.subject,
        "grants": [
            {
                "id": str(grant.id),
                "organization_id": str(grant.organization_id),
                "scope_id": str(grant.scope_id),
                "role": grant.role,
            }
            for grant in grants
        ],
    }


@router.get("/organizations")
def list_my_organizations(
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
):
    statement = (
        select(Organization)
        .join(Grant, Grant.organization_id == Organization.id)
        .where(
            Grant.issuer == actor.issuer,
            Grant.subject == actor.subject,
            Grant.revoked_at.is_(None),
        )
        .distinct()
        .order_by(Organization.name)
    )
    organizations = db.scalars(statement).all()
    return [
        {"id": str(item.id), "name": item.name}
        for item in organizations
    ]


@router.get("/organizations/{organization_id}/scopes")
def list_my_scopes(
    organization_id: UUID,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
):
    statement = (
        select(Scope)
        .join(
            Grant,
            (Grant.organization_id == Scope.organization_id)
            & (Grant.scope_id == Scope.id),
        )
        .where(
            Scope.organization_id == organization_id,
            Grant.issuer == actor.issuer,
            Grant.subject == actor.subject,
            Grant.revoked_at.is_(None),
        )
        .distinct()
        .order_by(Scope.name)
    )
    scopes = db.scalars(statement).all()
    return [
        {"id": str(item.id), "organization_id": str(item.organization_id),
         "name": item.name}
        for item in scopes
    ]


@router.post(
    "/organizations/{organization_id}/scopes",
    response_model=ScopeView,
    status_code=201,
)
def create_scope(
    organization_id: UUID,
    payload: ScopeCreate,
    request: Request,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
):
    require_scope_role(
        db, actor, organization_id, payload.authorizing_scope_id, ADMIN_ROLE
    )

    scope = Scope(
        organization_id=organization_id,
        name=payload.name.strip(),
    )
    if not scope.name:
        raise HTTPException(status_code=422, detail="Scope name is required")

    try:
        db.add(scope)
        db.flush()

        # Keep the creating administrator authorized in the new scope.
        admin_grant = Grant(
            organization_id=organization_id,
            scope_id=scope.id,
            issuer=actor.issuer,
            subject=actor.subject,
            role="Organization Administrator",
            granted_at=datetime.now(timezone.utc),
        )
        db.add(admin_grant)
        db.flush()

        correlation_id = str(request.state.correlation_id)
        write_access_audit(
            db, actor, organization_id, scope.id,
            "scope.created", str(scope.id), "success", correlation_id,
        )
        write_access_audit(
            db, actor, organization_id, scope.id,
            "grant.created", str(admin_grant.id), "success", correlation_id,
        )

        db.commit()
        db.refresh(scope)
        return scope

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Scope could not be created because of a data conflict",
        )


@router.get(
    "/organizations/{organization_id}/scopes/{scope_id}/grants",
    response_model=list[GrantView],
)
def list_scope_grants(
    organization_id: UUID,
    scope_id: UUID,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
):
    require_scope_role(db, actor, organization_id, scope_id, READ_ROLES)
    statement = (
        select(Grant)
        .where(
            Grant.organization_id == organization_id,
            Grant.scope_id == scope_id,
        )
        .order_by(Grant.granted_at.desc())
    )
    return list(db.scalars(statement).all())


@router.post(
    "/organizations/{organization_id}/scopes/{scope_id}/grants",
    response_model=GrantView,
    status_code=201,
)
def create_scope_grant(
    organization_id: UUID,
    scope_id: UUID,
    payload: GrantCreate,
    request: Request,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
):
    require_scope_role(db, actor, organization_id, scope_id, ADMIN_ROLE)

    if payload.role not in GRANT_ROLES:
        raise HTTPException(status_code=422, detail="Unsupported grant role")

    grant = Grant(
        organization_id=organization_id,
        scope_id=scope_id,
        issuer=payload.issuer.strip(),
        subject=payload.subject.strip(),
        role=payload.role,
        granted_at=datetime.now(timezone.utc),
    )

    if not grant.issuer or not grant.subject:
        raise HTTPException(status_code=422, detail="Issuer and subject are required")

    try:
        db.add(grant)
        db.flush()
        write_access_audit(
            db, actor, organization_id, scope_id,
            "grant.created", str(grant.id), "success",
            str(request.state.correlation_id),
        )
        db.commit()
        db.refresh(grant)
        return grant
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An active grant already exists or the scope is invalid",
        )


@router.post(
    "/organizations/{organization_id}/scopes/{scope_id}/grants/{grant_id}/revoke",
    status_code=204,
)
def revoke_scope_grant(
    organization_id: UUID,
    scope_id: UUID,
    grant_id: UUID,
    request: Request,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
):
    require_scope_role(db, actor, organization_id, scope_id, ADMIN_ROLE)

    grant = db.scalar(
        select(Grant).where(
            Grant.id == grant_id,
            Grant.organization_id == organization_id,
            Grant.scope_id == scope_id,
        )
    )
    if grant is None:
        raise HTTPException(status_code=404, detail="Resource not found")
    if grant.revoked_at is not None:
        raise HTTPException(status_code=409, detail="Grant is already revoked")

    grant.revoked_at = datetime.now(timezone.utc)
    write_access_audit(
        db, actor, organization_id, scope_id,
        "grant.revoked", str(grant.id), "success",
        str(request.state.correlation_id),
    )
    db.commit()
    return Response(status_code=204)
