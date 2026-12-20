import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

import app.security.identity as identity


ISSUER = "https://identity.example.test/"
AUDIENCE = "p01-api"


@pytest.fixture(scope="module")
def signing_keys():
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )
    return private_key, private_key.public_key()


@pytest.fixture
def configured_identity(monkeypatch, signing_keys):
    private_key, public_key = signing_keys

    class FakeSigningKey:
        key = public_key

    class FakeJWKClient:
        def __init__(self, url):
            assert url == "https://identity.example.test/jwks"

        def get_signing_key_from_jwt(self, token):
            return FakeSigningKey()

    monkeypatch.setattr(
        identity,
        "get_settings",
        lambda: type(
            "Settings",
            (),
            {
                "oidc_issuer": ISSUER,
                "oidc_audience": AUDIENCE,
                "oidc_jwks_url": "https://identity.example.test/jwks",
            },
        )(),
    )

    monkeypatch.setattr(
        identity,
        "PyJWKClient",
        FakeJWKClient,
    )

    def make_token(**overrides):
        now = int(time.time())
        claims = {
            "iss": ISSUER,
            "sub": "user-123",
            "aud": AUDIENCE,
            "iat": now,
            "exp": now + 300,
        }
        claims.update(overrides)
        return jwt.encode(claims, private_key, algorithm="RS256")

    return make_token


def bearer(token):
    return HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials=token,
    )


def test_missing_credentials_returns_401():
    with pytest.raises(HTTPException) as exc:
        identity.get_current_actor(credentials=None)

    assert exc.value.status_code == 401


def test_missing_oidc_configuration_returns_503(monkeypatch):
    monkeypatch.setattr(
        identity,
        "get_settings",
        lambda: type(
            "Settings",
            (),
            {
                "oidc_issuer": None,
                "oidc_audience": None,
                "oidc_jwks_url": None,
            },
        )(),
    )

    with pytest.raises(HTTPException) as exc:
        identity.get_current_actor(credentials=bearer("placeholder"))

    assert exc.value.status_code == 503


def test_valid_token_returns_stable_actor(configured_identity):
    token = configured_identity()

    actor = identity.get_current_actor(credentials=bearer(token))

    assert actor.issuer == ISSUER
    assert actor.subject == "user-123"


def test_expired_token_returns_401(configured_identity):
    token = configured_identity(
        exp=int(time.time()) - 60,
        iat=int(time.time()) - 120,
    )

    with pytest.raises(HTTPException) as exc:
        identity.get_current_actor(credentials=bearer(token))

    assert exc.value.status_code == 401


def test_wrong_audience_returns_401(configured_identity):
    token = configured_identity(aud="different-api")

    with pytest.raises(HTTPException) as exc:
        identity.get_current_actor(credentials=bearer(token))

    assert exc.value.status_code == 401


def test_wrong_issuer_returns_401(configured_identity):
    token = configured_identity(iss="https://wrong-issuer.example.test/")

    with pytest.raises(HTTPException) as exc:
        identity.get_current_actor(credentials=bearer(token))

    assert exc.value.status_code == 401


def test_missing_subject_returns_401(configured_identity):
    token = configured_identity(sub=None)

    with pytest.raises(HTTPException) as exc:
        identity.get_current_actor(credentials=bearer(token))

    assert exc.value.status_code == 401


def test_malformed_token_returns_401(configured_identity):
    with pytest.raises(HTTPException) as exc:
        identity.get_current_actor(credentials=bearer("not.a.valid.jwt"))

    assert exc.value.status_code == 401


def test_jwks_connection_failure_returns_503(configured_identity, monkeypatch):
    token = configured_identity()

    class UnavailableJWKClient:
        def __init__(self, url):
            pass

        def get_signing_key_from_jwt(self, token):
            raise identity.PyJWKClientConnectionError(
                "JWKS endpoint unavailable"
            )

    monkeypatch.setattr(identity, "PyJWKClient", UnavailableJWKClient)

    with pytest.raises(HTTPException) as exc:
        identity.get_current_actor(credentials=bearer(token))

    assert exc.value.status_code == 503
    assert exc.value.detail == "Identity provider temporarily unavailable"
def test_local_synthetic_token_is_accepted(monkeypatch):
    monkeypatch.setattr(
        identity,
        "get_settings",
        lambda: type("Settings", (), {"app_env": "local"})(),
    )

    actor = identity.get_current_actor(
        credentials=bearer(identity.LOCAL_DEV_TOKEN)
    )

    assert actor.issuer == identity.LOCAL_DEV_ISSUER
    assert actor.subject == identity.LOCAL_DEV_SUBJECT


def test_shared_mode_rejects_local_synthetic_token(monkeypatch):
    monkeypatch.setattr(
        identity,
        "get_settings",
        lambda: type("Settings", (), {"app_env": "shared"})(),
    )

    with pytest.raises(HTTPException) as exc:
        identity.get_current_actor(
            credentials=bearer(identity.LOCAL_DEV_TOKEN)
        )

    assert exc.value.status_code == 401
