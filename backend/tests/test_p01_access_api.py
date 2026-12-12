from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import AuditEvent, Grant, Organization, Scope
from app.db.session import get_db
from app.main import app
from app.security.identity import Actor, get_current_actor
from app.services.access_service import require_scope_role


@pytest.fixture
def access_environment():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )

    db = TestingSession()

    organization = Organization(name="P01 Test Organization")
    db.add(organization)
    db.flush()

    scope = Scope(
        organization_id=organization.id,
        name="P01 Test Scope",
    )
    db.add(scope)
    db.flush()

    admin = Actor(
        issuer="https://identity.example.test/",
        subject="admin-001",
    )
    analyst = Actor(
        issuer="https://identity.example.test/",
        subject="analyst-001",
    )

    admin_grant = Grant(
        organization_id=organization.id,
        scope_id=scope.id,
        issuer=admin.issuer,
        subject=admin.subject,
        role="Organization Administrator",
        granted_at=datetime.now(timezone.utc),
    )
    db.add(admin_grant)
    db.commit()

    current_actor = {"value": admin}

    def override_db():
        yield db

    def override_actor():
        return current_actor["value"]

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_actor] = override_actor

    client = TestClient(app)

    yield {
        "client": client,
        "db": db,
        "organization": organization,
        "scope": scope,
        "admin": admin,
        "analyst": analyst,
        "current_actor": current_actor,
    }

    app.dependency_overrides.clear()
    db.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_admin_can_list_grants_in_own_scope(access_environment):
    env = access_environment

    response = env["client"].get(
        f"/access/organizations/{env['organization'].id}"
        f"/scopes/{env['scope'].id}/grants"
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["role"] == "Organization Administrator"


def test_analyst_cannot_list_scope_grants(access_environment):
    env = access_environment
    env["current_actor"]["value"] = env["analyst"]

    response = env["client"].get(
        f"/access/organizations/{env['organization'].id}"
        f"/scopes/{env['scope'].id}/grants"
    )

    assert response.status_code == 404


def test_cross_scope_access_is_hidden(access_environment):
    env = access_environment

    other_scope = Scope(
        organization_id=env["organization"].id,
        name="Other Scope",
    )
    env["db"].add(other_scope)
    env["db"].commit()

    response = env["client"].get(
        f"/access/organizations/{env['organization'].id}"
        f"/scopes/{other_scope.id}/grants"
    )

    assert response.status_code == 404


def test_admin_role_does_not_satisfy_approver_permission(access_environment):
    env = access_environment

    with pytest.raises(HTTPException) as exc:
        require_scope_role(
            env["db"],
            env["admin"],
            env["organization"].id,
            env["scope"].id,
            ("Policy Approver",),
        )

    assert exc.value.status_code == 404


def test_admin_can_create_grant_and_audit_event(access_environment):
    env = access_environment

    response = env["client"].post(
        f"/access/organizations/{env['organization'].id}"
        f"/scopes/{env['scope'].id}/grants",
        json={
            "issuer": env["analyst"].issuer,
            "subject": env["analyst"].subject,
            "role": "Policy Analyst",
        },
    )

    assert response.status_code == 201
    correlation_id = response.headers["X-Request-ID"]
    UUID(correlation_id)
    assert response.json()["role"] == "Policy Analyst"

    audit_events = list(
        env["db"].scalars(
            select(AuditEvent).where(
                AuditEvent.action == "grant.created"
            )
        ).all()
    )

    assert len(audit_events) == 1
    assert audit_events[0].actor_subject == env["admin"].subject
    assert audit_events[0].result == "success"
    assert audit_events[0].correlation_id == correlation_id


def test_revocation_removes_access_on_next_request(access_environment):
    env = access_environment

    create_response = env["client"].post(
        f"/access/organizations/{env['organization'].id}"
        f"/scopes/{env['scope'].id}/grants",
        json={
            "issuer": env["analyst"].issuer,
            "subject": env["analyst"].subject,
            "role": "Policy Analyst",
        },
    )

    assert create_response.status_code == 201
    grant_id = create_response.json()["id"]

    revoke_response = env["client"].post(
        f"/access/organizations/{env['organization'].id}"
        f"/scopes/{env['scope'].id}/grants/{grant_id}/revoke"
    )

    assert revoke_response.status_code == 204
    revoke_correlation_id = revoke_response.headers["X-Request-ID"]
    UUID(revoke_correlation_id)

    env["current_actor"]["value"] = env["analyst"]

    access_response = env["client"].get("/access/me")

    assert access_response.status_code == 200
    assert access_response.json()["grants"] == []

    audit_events = list(
        env["db"].scalars(
            select(AuditEvent).where(
                AuditEvent.action == "grant.revoked"
            )
        ).all()
    )

    assert len(audit_events) == 1
    assert audit_events[0].actor_subject == env["admin"].subject
    assert audit_events[0].reference == grant_id
    assert audit_events[0].correlation_id == revoke_correlation_id


def test_invalid_role_is_rejected(access_environment):
    env = access_environment

    response = env["client"].post(
        f"/access/organizations/{env['organization'].id}"
        f"/scopes/{env['scope'].id}/grants",
        json={
            "issuer": env["analyst"].issuer,
            "subject": env["analyst"].subject,
            "role": "Super Administrator",
        },
    )

    assert response.status_code == 422


def test_actor_sees_only_organizations_with_active_grants(access_environment):
    env = access_environment
    other_org = Organization(name="Unassigned Organization")
    env["db"].add(other_org)
    env["db"].commit()

    response = env["client"].get("/access/organizations")

    assert response.status_code == 200
    assert [item["name"] for item in response.json()] == [
        "P01 Test Organization"
    ]


def test_actor_sees_only_scopes_with_active_grants(access_environment):
    env = access_environment
    other_scope = Scope(
        organization_id=env["organization"].id,
        name="Unassigned Scope",
    )
    env["db"].add(other_scope)
    env["db"].commit()

    response = env["client"].get(
        f"/access/organizations/{env['organization'].id}/scopes"
    )

    assert response.status_code == 200
    assert [item["name"] for item in response.json()] == [
        "P01 Test Scope"
    ]


def test_admin_can_create_scope_and_receives_admin_grant(access_environment):
    env = access_environment
    response = env["client"].post(
        f"/access/organizations/{env['organization'].id}/scopes",
        json={
            "name": "Scope A2",
            "authorizing_scope_id": str(env["scope"].id),
        },
    )

    assert response.status_code == 201
    created_scope_id = response.json()["id"]

    grant = env["db"].scalar(
        select(Grant).where(
            Grant.scope_id == UUID(created_scope_id),
            Grant.subject == env["admin"].subject,
            Grant.revoked_at.is_(None),
        )
    )
    assert grant is not None
    assert grant.role == "Organization Administrator"

    actions = set(
        env["db"].scalars(
            select(AuditEvent.action).where(
                AuditEvent.scope_id == UUID(created_scope_id)
            )
        ).all()
    )
    assert "scope.created" in actions
    assert "grant.created" in actions


def test_analyst_cannot_create_scope(access_environment):
    env = access_environment
    env["current_actor"]["value"] = env["analyst"]

    response = env["client"].post(
        f"/access/organizations/{env['organization'].id}/scopes",
        json={
            "name": "Unauthorized Scope",
            "authorizing_scope_id": str(env["scope"].id),
        },
    )

    assert response.status_code == 404


def test_scope_creation_cannot_use_another_organizations_scope(access_environment):
    env = access_environment
    other_org = Organization(name="Other Organization")
    env["db"].add(other_org)
    env["db"].flush()
    other_scope = Scope(
        organization_id=other_org.id,
        name="Other Organization Scope",
    )
    env["db"].add(other_scope)
    env["db"].commit()

    response = env["client"].post(
        f"/access/organizations/{env['organization'].id}/scopes",
        json={
            "name": "Cross Organization Scope",
            "authorizing_scope_id": str(other_scope.id),
        },
    )

    assert response.status_code == 404
