from datetime import datetime, timezone

from uuid import UUID

import pytest
from sqlalchemy import create_engine, select, func, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import AuditEvent, Grant, Organization, Scope
from app.security.identity import Actor
from app.services.provisioning_service import provision_initial_scope


@pytest.fixture
def provisioning_db():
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
    factory = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )
    db = factory()

    yield db

    db.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def operator():
    return Actor(
        issuer="https://operator.example.test/",
        subject="operator-001",
    )


def test_initial_provisioning_creates_all_records(provisioning_db, operator):
    result = provision_initial_scope(
        db=provisioning_db,
        operator=operator,
        organization_name="Synthetic Organization A",
        scope_name="Scope A1",
        administrator_issuer="https://identity.example.test/",
        administrator_subject="admin-a",
    )

    organization = provisioning_db.get(
        Organization, UUID(result["organization_id"])
    )
    scope = provisioning_db.get(Scope, UUID(result["scope_id"]))
    grant = provisioning_db.get(Grant, UUID(result["initial_grant_id"]))

    assert organization.name == "Synthetic Organization A"
    assert scope.organization_id == organization.id
    assert scope.name == "Scope A1"
    assert grant.organization_id == organization.id
    assert grant.scope_id == scope.id
    assert grant.role == "Organization Administrator"
    assert grant.issuer == "https://identity.example.test/"
    assert grant.subject == "admin-a"

    audit = provisioning_db.scalar(
        select(AuditEvent).where(
            AuditEvent.action == "organization.scope.initially_provisioned"
        )
    )
    assert audit is not None
    assert audit.actor_issuer == operator.issuer
    assert audit.actor_subject == operator.subject
    assert audit.organization_id == organization.id
    assert audit.scope_id == scope.id
    assert audit.correlation_id == result["correlation_id"]
    assert audit.result == "success"


def test_duplicate_initial_provisioning_is_rejected(
    provisioning_db, operator
):
    arguments = {
        "db": provisioning_db,
        "operator": operator,
        "organization_name": "Synthetic Organization A",
        "scope_name": "Scope A1",
        "administrator_issuer": "https://identity.example.test/",
        "administrator_subject": "admin-a",
    }

    provision_initial_scope(**arguments)

    with pytest.raises(ValueError, match="Organization already exists"):
        provision_initial_scope(**arguments)

    assert provisioning_db.scalar(
        select(func.count()).select_from(Organization)
    ) == 1
    assert provisioning_db.scalar(
        select(func.count()).select_from(Scope)
    ) == 1
    assert provisioning_db.scalar(
        select(func.count()).select_from(Grant)
    ) == 1
    assert provisioning_db.scalar(
        select(func.count()).select_from(AuditEvent)
    ) == 1


def test_missing_identity_is_rejected_without_records(
    provisioning_db, operator
):
    with pytest.raises(ValueError, match="required"):
        provision_initial_scope(
            db=provisioning_db,
            operator=operator,
            organization_name="Synthetic Organization",
            scope_name="Scope A1",
            administrator_issuer="",
            administrator_subject="admin-a",
        )

    assert provisioning_db.scalar(
        select(func.count()).select_from(Organization)
    ) == 0
