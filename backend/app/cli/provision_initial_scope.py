import argparse
import os
import sys

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.security.identity import Actor, get_current_actor
from app.services.provisioning_service import provision_initial_scope


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Operator-controlled P01 initial organization provisioning."
    )
    parser.add_argument("--organization", required=True)
    parser.add_argument("--scope", required=True)
    parser.add_argument("--administrator-issuer", required=True)
    parser.add_argument("--administrator-subject", required=True)
    args = parser.parse_args()

    settings = get_settings()

    if settings.app_env == "local":
        operator_issuer = os.getenv("P01_BOOTSTRAP_OPERATOR_ISSUER", "").strip()
        operator_subject = os.getenv("P01_BOOTSTRAP_OPERATOR_SUBJECT", "").strip()

        if not operator_issuer or not operator_subject:
            print(
                "Local mode requires explicit P01_BOOTSTRAP_OPERATOR_ISSUER "
                "and P01_BOOTSTRAP_OPERATOR_SUBJECT.",
                file=sys.stderr,
            )
            return 2

        operator = Actor(
            issuer=operator_issuer,
            subject=operator_subject,
        )

    else:
        token = os.getenv("P01_BOOTSTRAP_OPERATOR_TOKEN", "").strip()
        if not token:
            print(
                "Shared mode requires P01_BOOTSTRAP_OPERATOR_TOKEN.",
                file=sys.stderr,
            )
            return 2

        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials=token,
        )

        try:
            operator = get_current_actor(credentials)
        except HTTPException as exc:
            print(
                f"Operator identity verification failed: HTTP {exc.status_code}",
                file=sys.stderr,
            )
            return 2

    session = get_session_factory()()
    try:
        result = provision_initial_scope(
            db=session,
            operator=operator,
            organization_name=args.organization,
            scope_name=args.scope,
            administrator_issuer=args.administrator_issuer,
            administrator_subject=args.administrator_subject,
        )

        print("Initial provisioning completed.")
        for key, value in result.items():
            print(f"{key}: {value}")
        return 0

    except ValueError as exc:
        print(f"Provisioning rejected: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(
            f"Provisioning failed: {type(exc).__name__}",
            file=sys.stderr,
        )
        return 1
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
