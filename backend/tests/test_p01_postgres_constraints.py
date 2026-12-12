import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.engine import make_url


EXPECTED_MIGRATION = "c91e7a2b4d60"
TEST_DATABASE_PREFIX = "aa007_p01_test_"


@pytest.fixture
def postgres_connection():
    database_url = os.getenv("P01_POSTGRES_TEST_DATABASE_URL")

    if not database_url:
        pytest.skip("Set P01_POSTGRES_TEST_DATABASE_URL to run PostgreSQL integration tests.")

    parsed_url = make_url(database_url)

    if not parsed_url.database or not parsed_url.database.startswith(TEST_DATABASE_PREFIX):
        pytest.fail(
            "Safety check failed: PostgreSQL integration tests may only use "
            f"a database whose name starts with {TEST_DATABASE_PREFIX!r}."
        )

    if not parsed_url.drivername.startswith("postgresql"):
        pytest.fail("PostgreSQL integration tests require a PostgreSQL connection.")

    engine = create_engine(database_url, pool_pre_ping=True)

    try:
        with engine.connect() as connection:
            current_database = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()

            if not current_database.startswith(TEST_DATABASE_PREFIX):
                pytest.fail("Connected database failed the test-database safety check.")

            migration = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

            if migration != EXPECTED_MIGRATION:
                pytest.fail(
                    f"Expected migration {EXPECTED_MIGRATION}, found {migration}."
                )

            connection.commit()
            transaction = connection.begin()
            try:
                yield connection
            finally:
                if transaction.is_active:
                    transaction.rollback()
    finally:
        engine.dispose()


def create_organization(connection, name):
    organization_id = uuid4()

    connection.execute(
        text("""
            INSERT INTO organizations (id, name, created_at)
            VALUES (:id, :name, now())
        """),
        {"id": organization_id, "name": name},
    )

    return organization_id


def create_scope(connection, organization_id, name):
    scope_id = uuid4()

    connection.execute(
        text("""
            INSERT INTO scopes (id, organization_id, name, created_at)
            VALUES (:id, :organization_id, :name, now())
        """),
        {
            "id": scope_id,
            "organization_id": organization_id,
            "name": name,
        },
    )

    return scope_id


def insert_grant(
    connection,
    organization_id,
    scope_id,
    subject,
    role="Policy Analyst",
):
    grant_id = uuid4()

    connection.execute(
        text("""
            INSERT INTO grants (
                id, organization_id, scope_id, issuer, subject,
                role, granted_at, revoked_at
            )
            VALUES (
                :id, :organization_id, :scope_id, :issuer, :subject,
                :role, now(), NULL
            )
        """),
        {
            "id": grant_id,
            "organization_id": organization_id,
            "scope_id": scope_id,
            "issuer": "https://issuer.test",
            "subject": subject,
            "role": role,
        },
    )

    return grant_id


def test_organizations_and_scopes_can_be_created(postgres_connection):
    organization_a = create_organization(postgres_connection, "Synthetic Organization A")
    organization_b = create_organization(postgres_connection, "Synthetic Organization B")

    scope_a1 = create_scope(postgres_connection, organization_a, "Scope A1")
    scope_a2 = create_scope(postgres_connection, organization_a, "Scope A2")
    scope_b1 = create_scope(postgres_connection, organization_b, "Scope B1")

    assert organization_a != organization_b
    assert len({scope_a1, scope_a2, scope_b1}) == 3


def test_valid_scoped_grant_can_be_created(postgres_connection):
    organization_id = create_organization(postgres_connection, "Synthetic Organization")
    scope_id = create_scope(postgres_connection, organization_id, "Synthetic Scope")

    grant_id = insert_grant(
        postgres_connection,
        organization_id,
        scope_id,
        "synthetic-user-1",
    )

    stored_grant = postgres_connection.execute(
        text("SELECT role FROM grants WHERE id = :id"),
        {"id": grant_id},
    ).scalar_one()

    assert stored_grant == "Policy Analyst"


def test_cross_organization_grant_is_rejected(postgres_connection):
    organization_a = create_organization(postgres_connection, "Organization A")
    organization_b = create_organization(postgres_connection, "Organization B")
    scope_b = create_scope(postgres_connection, organization_b, "Scope B")

    with pytest.raises(IntegrityError):
        with postgres_connection.begin_nested():
            insert_grant(
                postgres_connection,
                organization_a,
                scope_b,
                "synthetic-user-2",
            )


def test_invalid_grant_role_is_rejected(postgres_connection):
    organization_id = create_organization(postgres_connection, "Synthetic Organization")
    scope_id = create_scope(postgres_connection, organization_id, "Synthetic Scope")

    with pytest.raises(IntegrityError):
        with postgres_connection.begin_nested():
            insert_grant(
                postgres_connection,
                organization_id,
                scope_id,
                "synthetic-user-3",
                role="Super Administrator",
            )


def test_duplicate_active_grant_is_rejected(postgres_connection):
    organization_id = create_organization(postgres_connection, "Synthetic Organization")
    scope_id = create_scope(postgres_connection, organization_id, "Synthetic Scope")

    insert_grant(
        postgres_connection,
        organization_id,
        scope_id,
        "synthetic-user-4",
    )

    with pytest.raises(IntegrityError):
        with postgres_connection.begin_nested():
            insert_grant(
                postgres_connection,
                organization_id,
                scope_id,
                "synthetic-user-4",
            )


def test_regrant_is_allowed_after_revocation(postgres_connection):
    organization_id = create_organization(postgres_connection, "Synthetic Organization")
    scope_id = create_scope(postgres_connection, organization_id, "Synthetic Scope")

    original_grant = insert_grant(
        postgres_connection,
        organization_id,
        scope_id,
        "synthetic-user-5",
    )

    postgres_connection.execute(
        text("UPDATE grants SET revoked_at = now() WHERE id = :id"),
        {"id": original_grant},
    )

    replacement_grant = insert_grant(
        postgres_connection,
        organization_id,
        scope_id,
        "synthetic-user-5",
    )

    assert replacement_grant != original_grant


def test_cross_organization_audit_event_is_rejected(postgres_connection):
    organization_a = create_organization(postgres_connection, "Organization A")
    organization_b = create_organization(postgres_connection, "Organization B")
    scope_b = create_scope(postgres_connection, organization_b, "Scope B")

    with pytest.raises(IntegrityError):
        with postgres_connection.begin_nested():
            postgres_connection.execute(
                text("""
                    INSERT INTO audit_events (
                        id, action, actor_issuer, actor_subject,
                        organization_id, scope_id, reference,
                        occurred_at, result
                    )
                    VALUES (
                        :id, :action, :issuer, :subject,
                        :organization_id, :scope_id, :reference,
                        now(), :result
                    )
                """),
                {
                    "id": uuid4(),
                    "action": "synthetic_test",
                    "issuer": "https://issuer.test",
                    "subject": "synthetic-user-6",
                    "organization_id": organization_a,
                    "scope_id": scope_b,
                    "reference": "synthetic-reference",
                    "result": "success",
                },
            )
