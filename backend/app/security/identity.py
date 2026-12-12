from dataclasses import dataclass

import jwt
from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient, PyJWTError
from jwt.exceptions import PyJWKClientConnectionError

from app.core.config import get_settings

bearer_scheme = HTTPBearer(auto_error=False)

LOCAL_DEV_TOKEN = "local-development-only"
LOCAL_DEV_ISSUER = "http://localhost/aa007-local"
LOCAL_DEV_SUBJECT = "local-admin"


@dataclass(frozen=True)
class Actor:
    issuer: str
    subject: str


def get_current_actor(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> Actor:
    """Authenticate local development identity or verify a real OIDC token."""

    settings = get_settings()

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Authentication required")

    if credentials.credentials == LOCAL_DEV_TOKEN:
        if settings.app_env != "local":
            raise HTTPException(status_code=401, detail="Invalid or expired identity token")

        return Actor(
            issuer=LOCAL_DEV_ISSUER,
            subject=LOCAL_DEV_SUBJECT,
        )

    if not settings.oidc_issuer or not settings.oidc_audience or not settings.oidc_jwks_url:
        raise HTTPException(
            status_code=503,
            detail="OIDC authentication is not configured",
        )

    try:
        jwks_client = PyJWKClient(settings.oidc_jwks_url)
        signing_key = jwks_client.get_signing_key_from_jwt(
            credentials.credentials
        )

        claims = jwt.decode(
            credentials.credentials,
            signing_key.key,
            algorithms=["RS256"],
            issuer=settings.oidc_issuer,
            audience=settings.oidc_audience,
            options={
                "require": ["exp", "iat", "iss", "sub", "aud"],
                "verify_signature": True,
                "verify_exp": True,
                "verify_iss": True,
                "verify_aud": True,
            },
        )

        issuer = claims.get("iss")
        subject = claims.get("sub")

        if not isinstance(issuer, str) or not issuer:
            raise PyJWTError("Missing issuer")
        if not isinstance(subject, str) or not subject:
            raise PyJWTError("Missing subject")

        return Actor(issuer=issuer, subject=subject)

    except PyJWKClientConnectionError:
        raise HTTPException(
            status_code=503,
            detail="Identity provider temporarily unavailable",
        )
    except PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired identity token")
    except Exception:
        raise HTTPException(status_code=401, detail="Identity verification failed")
