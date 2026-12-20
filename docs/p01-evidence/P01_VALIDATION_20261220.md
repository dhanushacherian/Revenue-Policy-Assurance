# P01 Validation Record — 2026-12-20

## Repository and environment

- Repository: `https://github.com/dhanushacherian/Revenue-Policy-Assurance`
- Branch: `p01/database-foundation`
- Validation relates to the working tree based on commit `fec35f9bfd16a563f07b9c9ea6ba14538029207a06bab14c76d0403cb8eb39a9`.
- Backend container image: `publication-backend`
- Backend image ID: `sha256:455f7b88bdb663e5d5c39f86e45d14f0e191d55c3e2c6cbdd34b53c88bca720c`
- Backend validation ran in the Linux Docker environment.
- Application database was preserved.

## F-01 identity isolation and route verification

### Local mode

- `APP_ENV=local`
- `GET /leads`: HTTP 200
- `/workflow/run`: local-mode guard registered
- Result: passed; exit code 0.

### Shared mode

- `APP_ENV=shared`
- `GET /health`: HTTP 200
- `GET /leads`: HTTP 404
- `GET /audit/f01-probe`: HTTP 404
- `/workflow/run`: local-mode guard registered
- Result: passed; exit code 0.

Identity tests verify that the local synthetic token is accepted in local mode and rejected in shared mode.

Docker Compose database, backend and frontend ports are bound to `127.0.0.1`.

Detailed route evidence: `F01_ROUTE_VERIFICATION_20261220.md`.

## Migration validation

The isolated P01 test database was migrated to revision `c91e7a2b4d60`, following the initial migration `d6047f961f2d`.

PostgreSQL restart persistence was verified against an isolated P01 test database. The application database `aa007` was not reset or destructively modified.

## Test results

| Validation | Result |
|---|---:|
| Full backend regression suite | 62 passed in 3.14 seconds |
| Identity test suite | 11 passed in 0.66 seconds |
| PostgreSQL constraints/integration file | 8 passed in 2.46 seconds |
| Targeted F-05 PostgreSQL test | 1 passed in 2.74 seconds |

Targeted results are subsets of the full suite where applicable. Do not add them to the full-suite total.

The historical committed baseline collected 59 tests. The current working-tree suite collected and passed 62 tests.

## F-05 revocation and audit evidence

Browser evidence records:
- Auditor protected request returned HTTP 200 before revocation.
- Administrator revocation message was displayed.
- Auditor protected request returned HTTP 404 after revocation.
- The browser session token remained unchanged.

The updated PostgreSQL integration test separately verifies auditor grant revocation, denial of a protected request using the same token, and persisted audit attribution including actor, target grant, successful result and correlation ID.

The browser and PostgreSQL evidence are separate test runs.

Product Lead clarification: interactive enterprise identity-provider login is not a mandatory P01 deliverable. The existing-session revocation requirement is evaluated using the approved isolated synthetic identity approach.

## Frontend lint

Oxlint checked 5 files and 116 rules:
- 0 errors
- 3 non-blocking React effect warnings in `P01Access.tsx`

The warnings remain recorded as N-01 in the gap register.

## Git integrity and scope

Earlier `git diff --check` completed without whitespace errors. Line-ending conversion warnings were reported for modified test files; these were not whitespace errors.

Recovery backups and local database backup files must remain outside the submitted Git changes and sanitized evidence package.

## Acceptance status

This record documents validation evidence only. It does not imply Product Lead acceptance or P01 phase closure. The final tested commit SHA and final evidence-package SHA-256 must be recorded after final review and packaging.
