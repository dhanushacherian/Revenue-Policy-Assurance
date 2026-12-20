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


# ---------------------------------------------------------------------------
# P01 V01-02 / V01-03: PostgreSQL-backed protected API authorization tests
# ---------------------------------------------------------------------------

import time
from types import SimpleNamespace

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.db.session import get_db
from app.main import app
import app.security.identity as identity


API_TEST_ISSUER = "https://issuer.test"
API_TEST_AUDIENCE = "p01-api"


@pytest.fixture
def postgres_api_client(postgres_connection, monkeypatch):
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )
    public_key = private_key.public_key()

    class FakeSigningKey:
        key = public_key

    class FakeJWKClient:
        def __init__(self, url):
            self.url = url

        def get_signing_key_from_jwt(self, token):
            return FakeSigningKey()

    monkeypatch.setattr(identity, "PyJWKClient", FakeJWKClient)
    monkeypatch.setattr(
        identity,
        "get_settings",
        lambda: SimpleNamespace(
            app_env="shared",
            oidc_issuer=API_TEST_ISSUER,
            oidc_audience=API_TEST_AUDIENCE,
            oidc_jwks_url="https://issuer.test/jwks",
        ),
    )

    session_factory = sessionmaker(
        bind=postgres_connection,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )

    def override_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_db

    def make_token(subject, audience=API_TEST_AUDIENCE, expired=False):
        now = int(time.time())
        return jwt.encode(
            {
                "iss": API_TEST_ISSUER,
                "sub": subject,
                "aud": audience,
                "iat": now - 120 if expired else now,
                "exp": now - 60 if expired else now + 300,
            },
            private_key,
            algorithm="RS256",
        )

    client = TestClient(app)

    try:
        yield client, make_token
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)


def test_postgres_protected_api_authorization_and_revocation(
    postgres_connection,
    postgres_api_client,
):
    client, make_token = postgres_api_client

    organization_a = create_organization(
        postgres_connection, "API Test Organization A"
    )
    organization_b = create_organization(
        postgres_connection, "API Test Organization B"
    )

    scope_a1 = create_scope(
        postgres_connection, organization_a, "API Test Scope A1"
    )
    scope_a2 = create_scope(
        postgres_connection, organization_a, "API Test Scope A2"
    )
    scope_b1 = create_scope(
        postgres_connection, organization_b, "API Test Scope B1"
    )

    insert_grant(
        postgres_connection,
        organization_a,
        scope_a1,
        "admin-a",
        role="Organization Administrator",
    )
    analyst_grant_id = insert_grant(
        postgres_connection,
        organization_a,
        scope_a1,
        "analyst-a",
        role="Policy Analyst",
    )
    insert_grant(
        postgres_connection,
        organization_a,
        scope_a1,
        "approver-a",
        role="Policy Approver",
    )
    insert_grant(
        postgres_connection,
        organization_a,
        scope_a1,
        "release-a",
        role="Release Manager",
    )
    auditor_grant_id = insert_grant(
        postgres_connection,
        organization_a,
        scope_a1,
        "auditor-a",
        role="Governance Auditor",
    )
    insert_grant(
        postgres_connection,
        organization_b,
        scope_b1,
        "admin-b",
        role="Organization Administrator",
    )

    # Authentication must reject missing, malformed and invalid-audience tokens.
    assert client.get("/access/me").status_code == 401

    assert client.get(
        "/access/me",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    ).status_code == 401

    wrong_audience = make_token("admin-a", audience="wrong-audience")
    assert client.get(
        "/access/me",
        headers={"Authorization": f"Bearer {wrong_audience}"},
    ).status_code == 401

    expired_token = make_token("admin-a", expired=True)
    assert client.get(
        "/access/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    ).status_code == 401

    admin_token = make_token("admin-a")
    analyst_token = make_token("analyst-a")
    approver_token = make_token("approver-a")
    release_token = make_token("release-a")
    auditor_token = make_token("auditor-a")

    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    analyst_headers = {"Authorization": f"Bearer {analyst_token}"}
    approver_headers = {"Authorization": f"Bearer {approver_token}"}
    release_headers = {"Authorization": f"Bearer {release_token}"}
    auditor_headers = {"Authorization": f"Bearer {auditor_token}"}

    # Authorized administrator can read grants in their own scope.
    own_scope_url = (
        f"/access/organizations/{organization_a}"
        f"/scopes/{scope_a1}/grants"
    )
    response = client.get(own_scope_url, headers=admin_headers)
    assert response.status_code == 200
    assert len(response.json()) == 5

    # Analyst cannot administer or read the grant list.
    assert client.get(
        own_scope_url, headers=analyst_headers
    ).status_code == 404

    grant_payload = {
        "issuer": API_TEST_ISSUER,
        "subject": "new-api-test-user",
        "role": "Policy Analyst",
    }
    assert client.post(
        own_scope_url,
        headers=analyst_headers,
        json=grant_payload,
    ).status_code == 404

    # Each additional actor sees only its assigned organization and scope.
    for actor_headers in (
        approver_headers,
        release_headers,
        auditor_headers,
    ):
        organizations = client.get("/access/organizations", headers=actor_headers)
        assert organizations.status_code == 200
        assert [item["id"] for item in organizations.json()] == [str(organization_a)]

        scopes = client.get(f"/access/organizations/{organization_a}/scopes", headers=actor_headers)
        assert scopes.status_code == 200
        assert [item["id"] for item in scopes.json()] == [str(scope_a1)]

    # Auditor can read grants; approver and release manager cannot.
    auditor_response = client.get(own_scope_url, headers=auditor_headers)
    assert auditor_response.status_code == 200
    assert len(auditor_response.json()) == 5

    assert client.get(own_scope_url, headers=approver_headers).status_code == 404
    assert client.get(own_scope_url, headers=release_headers).status_code == 404

    # An administrator cannot cross into another scope or organization.
    other_scope_url = (
        f"/access/organizations/{organization_a}"
        f"/scopes/{scope_a2}/grants"
    )
    other_org_url = (
        f"/access/organizations/{organization_b}"
        f"/scopes/{scope_b1}/grants"
    )
    assert client.get(
        other_scope_url, headers=admin_headers
    ).status_code == 404
    assert client.get(
        other_org_url, headers=admin_headers
    ).status_code == 404

    # Revoke the analyst's grant through the protected API.
    revoke_url = (
        f"/access/organizations/{organization_a}"
        f"/scopes/{scope_a1}/grants/{analyst_grant_id}/revoke"
    )
    revoke_response = client.post(
        revoke_url,
        headers=admin_headers,
    )
    assert revoke_response.status_code == 204

    # The same previously issued identity token must no longer have access.
    after_revocation = client.get(
        "/access/me",
        headers=analyst_headers,
    )
    assert after_revocation.status_code == 200
    assert after_revocation.json()["subject"] == "analyst-a"
    assert after_revocation.json()["grants"] == []

    # The same token is denied on the protected scope endpoint after revocation.
    assert client.get(own_scope_url, headers=analyst_headers).status_code == 404

    # Confirm revocation and its audit record persisted in PostgreSQL.
    stored_revocation = postgres_connection.execute(
        text("""
            SELECT revoked_at
            FROM grants
            WHERE id = :grant_id
        """),
        {"grant_id": analyst_grant_id},
    ).scalar_one()
    assert stored_revocation is not None

    audit = postgres_connection.execute(
        text("""
            SELECT action, actor_issuer, actor_subject,
                   reference, result, correlation_id
            FROM audit_events
            WHERE action = 'grant.revoked'
              AND reference = :reference
        """),
        {"reference": str(analyst_grant_id)},
    ).mappings().one()

    assert audit["actor_issuer"] == API_TEST_ISSUER
    assert audit["actor_subject"] == "admin-a"
    assert audit["result"] == "success"
    assert audit["correlation_id"]

    # Revoke the auditor grant using the administrator identity.
    auditor_revoke_url = (
        f"/access/organizations/{organization_a}"
        f"/scopes/{scope_a1}/grants/{auditor_grant_id}/revoke"
    )
    auditor_revoke_response = client.post(
        auditor_revoke_url,
        headers=admin_headers,
    )
    assert auditor_revoke_response.status_code == 204

    # The same previously issued auditor token must lose its grant.
    auditor_after_revocation = client.get(
        "/access/me",
        headers=auditor_headers,
    )
    assert auditor_after_revocation.status_code == 200
    assert auditor_after_revocation.json()["subject"] == "auditor-a"
    assert auditor_after_revocation.json()["grants"] == []

    # The same token must be denied on the protected grants endpoint.
    assert client.get(
        own_scope_url,
        headers=auditor_headers,
    ).status_code == 404

    # Confirm the exact auditor grant was revoked in PostgreSQL.
    auditor_stored_revocation = postgres_connection.execute(
        text("""
            SELECT revoked_at
            FROM grants
            WHERE id = :grant_id
        """),
        {"grant_id": auditor_grant_id},
    ).scalar_one()
    assert auditor_stored_revocation is not None

    auditor_audit = postgres_connection.execute(
        text("""
            SELECT action, actor_issuer, actor_subject,
                   reference, result, correlation_id
            FROM audit_events
            WHERE action = 'grant.revoked'
              AND reference = :reference
        """),
        {"reference": str(auditor_grant_id)},
    ).mappings().one()

    assert auditor_audit["actor_issuer"] == API_TEST_ISSUER
    assert auditor_audit["actor_subject"] == "admin-a"
    assert auditor_audit["reference"] == str(auditor_grant_id)
    assert auditor_audit["result"] == "success"
    assert auditor_audit["correlation_id"]
